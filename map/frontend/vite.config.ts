/// <reference types="vitest/config" />
import { randomBytes } from "node:crypto";
import { readFile } from "node:fs/promises";
import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

const MAPLIBRE_DISTRIBUTION_URL = new URL("./node_modules/maplibre-gl/dist/", import.meta.url);
// Since MapLibre 6.13 the worker is self-contained, and maplibre-gl-shared.mjs is an empty,
// deprecated file.
const MAPLIBRE_WORKER_ASSETS = ["maplibre-gl-worker.mjs"] as const;
const MAX_JAVASCRIPT_BYTES = 500_000;
// The MapLibre worker is an upstream file that we copy as it is and cannot split. It loads in a
// Web Worker, off the main thread, so it gets its own limit (our decision of December 28).
// MapLibre 6.23.1 ships it at 506,836 bytes. Every other output keeps MAX_JAVASCRIPT_BYTES.
const MAX_MAPLIBRE_WORKER_BYTES = 600_000;

/** Allow Vite's injected styles with a fresh nonce for each development page. */
function developmentStyleNonce(): Plugin {
  return {
    name: "development-style-nonce",
    apply: "serve",
    transformIndexHtml(html) {
      const nonce = randomBytes(24).toString("base64");
      return {
        html: html.replace("style-src 'self';", `style-src 'self' 'nonce-${nonce}';`),
        // Vite's CSS hot reload client reads this nonce when it creates style tags.
        tags: [{ tag: "meta", attrs: { property: "csp-nonce", nonce }, injectTo: "head" }],
      };
    },
  };
}

/** Serve and emit MapLibre's separately loaded worker module graph. */
function mapLibreWorkerAssets(): Plugin {
  return {
    name: "maplibre-worker-assets",
    configureServer(server) {
      server.middlewares.use(async (request, response, next) => {
        const requestPath = request.url?.split("?", 1)[0];
        const fileName = requestPath?.startsWith("/") ? requestPath.slice(1) : undefined;
        if (
          fileName === undefined ||
          !MAPLIBRE_WORKER_ASSETS.some((asset) => asset === fileName)
        ) {
          next();
          return;
        }

        try {
          const source = await readFile(new URL(fileName, MAPLIBRE_DISTRIBUTION_URL));
          response.setHeader("Content-Type", "text/javascript; charset=utf-8");
          response.end(source);
        } catch (error) {
          next(error);
        }
      });
    },
    async generateBundle(_options, bundle) {
      const oversizedFiles: string[] = [];
      for (const fileName of MAPLIBRE_WORKER_ASSETS) {
        const source = await readFile(new URL(fileName, MAPLIBRE_DISTRIBUTION_URL));
        if (source.byteLength > MAX_MAPLIBRE_WORKER_BYTES) {
          oversizedFiles.push(
            `${fileName} (${source.byteLength} bytes, limit ${MAX_MAPLIBRE_WORKER_BYTES})`,
          );
        }
        this.emitFile({
          fileName,
          source,
          type: "asset",
        });
      }

      for (const output of Object.values(bundle)) {
        if (output.type === "chunk" && Buffer.byteLength(output.code) > MAX_JAVASCRIPT_BYTES) {
          oversizedFiles.push(
            `${output.fileName} (${Buffer.byteLength(output.code)} bytes, limit ${MAX_JAVASCRIPT_BYTES})`,
          );
        }
      }
      if (oversizedFiles.length > 0) {
        this.error(
          `JavaScript outputs exceed their size limits: ${oversizedFiles.join(", ")}`,
        );
      }
    },
  };
}

export default defineConfig(({ command }) => ({
  // MapLibre's generated StructArrays rely on type-only class fields being erased.
  oxc:
    command === "build"
      ? {
          assumptions: { setPublicClassFields: true },
          typescript: { removeClassFieldsWithoutInitializer: true },
        }
      : undefined,
  plugins: [react(), tailwindcss(), mapLibreWorkerAssets(), developmentStyleNonce()],
  resolve: {
    alias: [
      {
        find: "@",
        replacement: fileURLToPath(new URL("./src", import.meta.url)),
      },
      ...(command === "build"
        ? [
            {
              find: /^maplibre-gl$/,
              replacement: fileURLToPath(
                new URL("./node_modules/maplibre-gl/src/index.ts", import.meta.url),
              ),
            },
          ]
        : []),
    ],
  },
  root: fileURLToPath(new URL(".", import.meta.url)),
  test: {
    include: ["test/**/*.test.{ts,tsx}"],
  },
  server: {
    proxy: {
      "/stac": {
        target: "http://127.0.0.1:8080",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/stac/, ""),
      },
      "/titiler": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/titiler/, ""),
      },
      "/api/auth": {
        target: "http://127.0.0.1:3000",
        changeOrigin: true,
      },
      "/field-capture-api": {
        target: "http://127.0.0.1:8081",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/field-capture-api/, ""),
      },
    },
  },
  build: {
    assetsDir: ".",
    emptyOutDir: true,
    outDir: "dist",
    rolldownOptions: {
      output: {
        assetFileNames: "[name]-[hash][extname]",
        chunkFileNames: "[name]-[hash].js",
        codeSplitting: {
          groups: [
            {
              maxSize: 600_000,
              name: "sensor-charts",
              test: /node_modules[\\/](echarts|zrender)[\\/]/,
            },
            {
              // React 19.3 alone would take the entry chunk past the 500 kB limit.
              maxSize: 500_000,
              name: "react",
              test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/,
            },
            {
              maxSize: 1_000_000,
              name: "maplibre",
              test: /node_modules[\\/]maplibre-gl[\\/]/,
            },
          ],
        },
        entryFileNames: "[name]-[hash].js",
        // Preserve initialization across MapLibre's circular source-module graph.
        strictExecutionOrder: true,
      },
    },
  },
}));
