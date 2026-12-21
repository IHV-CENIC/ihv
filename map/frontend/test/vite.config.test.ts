/** Check the Vite development style nonce and the unchanged production style policy. */

import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import { createServer, resolveConfig } from "vite";
import { describe, expect, it } from "vitest";

const ROOT = fileURLToPath(new URL("../", import.meta.url));

describe("developmentStyleNonce", () => {
  it(
    "gives development styles a fresh nonce without changing the build policy",
    { timeout: 30_000 },
    async () => {
      const source = await readFile(ROOT + "index.html", "utf8");
      const server = await createServer({ root: ROOT, server: { middlewareMode: true } });
      try {
        const nonces: string[] = [];
        for (const path of ["/", "/field-capture"]) {
          const html = await server.transformIndexHtml(path, source);
          const nonce = html.match(/property="csp-nonce" nonce="([^"]+)"/)?.[1];
          expect(nonce, "Vite styles need a nonce").toBeTruthy();
          expect(nonce).toMatch(/^[A-Za-z0-9+/]{32}$/);
          expect(html).toContain(`style-src 'self' 'nonce-${nonce}';`);
          expect(html).toContain("script-src 'self';");
          expect(html).not.toContain("unsafe-inline");
          nonces.push(String(nonce));
        }
        expect(nonces[0]).not.toBe(nonces[1]);
      } finally {
        await server.close();
      }
      for (const mode of ["production", "development"]) {
        const build = await resolveConfig({ root: ROOT, mode }, "build");
        expect(build.plugins.some((plugin) => plugin.name === "development-style-nonce")).toBe(
          false,
        );
        expect(build.html?.cspNonce).toBeUndefined();
      }
      expect(source).toContain("style-src 'self';");
      expect(source).not.toContain("nonce-");
    },
  );
});
