// Seekable file adapters for SplatTransform readFile and writeSource.
import { open, mkdir, unlink } from "node:fs/promises";
import { ReadStream } from "@playcanvas/splat-transform";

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
export const readFs = {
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
export const writeFs = {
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
