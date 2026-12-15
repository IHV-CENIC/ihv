// Write an SPZ copy of one composed PLY with the pinned SplatTransform writer.
// Usage: node spz_copy.mjs INPUT.ply OUTPUT.spz VERSION
// The output must not exist. The Python owner checks the SPZ header and publishes the copy.
import { readFile, writeSource, createChunkDataPool } from "@playcanvas/splat-transform";
import { readFs, writeFs } from "./splat_files.mjs";

const [input, output, version] = process.argv.slice(2);
const [source] = await readFile({ filename: input, inputFormat: "ply", fileSystem: readFs });
try {
  await writeSource(
    {
      filename: output,
      outputFormat: "spz",
      source,
      pool: createChunkDataPool(),
      options: { spzVersion: Number(version) },
    },
    writeFs,
  );
  console.log(
    "IHV_SPLAT_SPZ_RESULT " +
      JSON.stringify({ gaussians: source.meta.numGaussians, shBands: source.meta.shBands }),
  );
} finally {
  await source.close();
}
