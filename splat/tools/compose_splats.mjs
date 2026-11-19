import { open, readFile as readBytes, mkdir, unlink } from "node:fs/promises";
import {
  Transform,
  ReadStream,
  readFile,
  writeSource,
  createChunkDataPool,
  processSource,
  bakeTransform,
  concatSource,
} from "@playcanvas/splat-transform";
import { Mat4, Quat, Vec3 } from "playcanvas";

// I/O follows the upstream seekable ReadFileSystem/Writer interfaces. Numerical transforms
// remain owned by SplatTransform (MIT, playcanvas/splat-transform, pinned in package-lock).
class FileRange extends ReadStream {
  constructor(file, start, end) {
    super(end - start);
    this.file = file;
    this.position = start;
    this.end = end;
  }
  async pull(target) {
    const length = Math.min(target.length, this.end - this.position);
    if (!length) return 0;
    const { bytesRead } = await this.file.read(target, 0, length, this.position);
    this.position += bytesRead;
    this.bytesRead += bytesRead;
    return bytesRead;
  }
}
const readFs = {
  async createSource(filename) {
    const file = await open(filename, "r");
    const { size } = await file.stat();
    return {
      size,
      seekable: true,
      read: (start = 0, end = size) => new FileRange(file, start, end),
      close: () => file.close(),
    };
  },
};
const writeFs = {
  mkdir: (path) => mkdir(path, { recursive: true }),
  async createWriter(filename) {
    const file = await open(filename, "wx");
    let bytes = 0;
    return {
      get bytesWritten() {
        return bytes;
      },
      async write(data) {
        let offset = 0;
        while (offset < data.length) {
          const result = await file.write(data, offset, data.length - offset);
          if (!result.bytesWritten) throw Error("Short Gaussian write");
          offset += result.bytesWritten;
          bytes += result.bytesWritten;
        }
      },
      async close() {
        await file.sync();
        await file.close();
      },
      async abort() {
        await file.close().catch(() => {});
        await unlink(filename).catch(() => {});
      },
    };
  },
};
const relabel = (source, transform) => ({
  meta: { ...source.meta, transform: transform.clone() },
  read: (request) => source.read(request),
  close: () => source.close(),
});
const request = JSON.parse(await readBytes(process.argv[2], "utf8"));
const pool = createChunkDataPool();
const sources = [];
const tileCounts = [];
let normalizationObservations = 0;
try {
  for (const tile of request.tiles) {
    const [source] = await readFile({
      filename: tile.ply,
      inputFormat: "ply",
      fileSystem: readFs,
    });
    if (source.meta.shBands !== 3) throw Error("Expected SH3 source");
    const m = tile.transform,
      s = tile.scale;
    const rotation = new Mat4();
    rotation.set([
      m[0][0] / s,
      m[1][0] / s,
      m[2][0] / s,
      0,
      m[0][1] / s,
      m[1][1] / s,
      m[2][1] / s,
      0,
      m[0][2] / s,
      m[1][2] / s,
      m[2][2] / s,
      0,
      0,
      0,
      0,
      1,
    ]);
    const transform = new Transform(
      new Vec3(m[0][3], m[1][3], m[2][3]),
      new Quat().setFromMat4(rotation).normalize(),
      s,
    );
    const [x0, y0, x1, y1] = tile.bounds;
    const actions = [
      ["x", "gte", x0],
      ["x", tile.last_x ? "lte" : "lt", x1],
      ["y", "gte", y0],
      ["y", tile.last_y ? "lte" : "lt", y1],
    ].map(([columnName, comparator, value]) => ({
      kind: "filterByValue",
      columnName,
      comparator,
      value,
    }));
    const kept = await processSource(relabel(source, transform), actions, pool);
    if (kept.meta.numGaussians === 0) {
      await source.close();
      throw Error(`Tile ${tile.id} has no Gaussians in its owned core`);
    }
    tileCounts.push({
      id: tile.id,
      source: source.meta.numGaussians,
      retained: kept.meta.numGaussians,
    });
    const baked = bakeTransform(kept, Transform.IDENTITY);
    sources.push(relabel(baked, Transform.PLY));
  }
  const combined = concatSource(sources, pool);
  const normalized = {
    meta: combined.meta,
    close: () => combined.close(),
    async read(r) {
      await combined.read(r);
      const g = r.geometric;
      if (g) {
        const view = new Float32Array(g.data),
          stride = g.stride / 4,
          offset = g.fields.opacity.byteOffset / 4;
        for (let i = 0; i < g.count; i++) {
          const at = i * stride + offset;
          if (view[at] === 0 || view[at] === 1) {
            view[at] = view[at] === 0 ? 2 ** -24 : 1 - 2 ** -24;
            normalizationObservations++;
          }
        }
      }
    },
  };
  await writeSource(
    {
      filename: request.output,
      outputFormat: "ply",
      source: normalized,
      pool,
      options: { plyLogitOpacity: true },
    },
    writeFs,
  );
  console.log(
    "IHV_SPLAT_COMPOSE_RESULT " +
      JSON.stringify({
        gaussians: combined.meta.numGaussians,
        tiles: tileCounts,
        opacity_endpoint_normalization_observations: normalizationObservations,
        maximum_endpoint_alpha_change: normalizationObservations ? 2 ** -24 : 0,
      }),
  );
} finally {
  for (const source of sources) await source.close();
}
