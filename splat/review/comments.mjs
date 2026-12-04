import { createServer } from "node:http";
import { DatabaseSync } from "node:sqlite";
import { pathToFileURL } from "node:url";

const maxBody = 8192;
const postsPerMinute = 40;
const modelKeyPattern = /^[a-zA-Z0-9][a-zA-Z0-9-]{0,79}$/;

function json(response, status, data) {
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
  });
  response.end(JSON.stringify(data));
}

async function readJson(request) {
  let bytes = 0;
  const chunks = [];
  for await (const chunk of request.iterator({ destroyOnReturn: false })) {
    bytes += chunk.length;
    if (bytes > maxBody) {
      request.resume();
      return { status: 413, error: "Comment request is too large." };
    }
    chunks.push(chunk);
  }
  try {
    return { data: JSON.parse(Buffer.concat(chunks).toString("utf8")) };
  } catch {
    return { status: 400, error: "Invalid comment request." };
  }
}

export function catalogModelLookup(catalogUrl) {
  let keys = new Set();
  let refreshAt = 0;
  let refresh;
  return async (model) => {
    if (Date.now() >= refreshAt) {
      refresh ??= (async () => {
        const response = await fetch(catalogUrl, { signal: AbortSignal.timeout(4000) });
        if (!response.ok) throw new Error("Could not read the splat catalog.");
        const file = await response.text();
        const catalog = file.split("export const directionTrials = {")[1]?.split(/\n};/)[0];
        if (!catalog) throw new Error("Invalid splat catalog.");
        const entries = catalog.matchAll(/^  "?([a-zA-Z0-9][a-zA-Z0-9-]{0,79})"?:\s*\{/gm);
        keys = new Set(Array.from(entries, ([, key]) => key));
        if (!keys.size) throw new Error("Empty splat catalog.");
        refreshAt = Date.now() + 30000;
      })().finally(() => {
        refresh = undefined;
      });
      await refresh;
    }
    return keys.has(model);
  };
}

export function createCommentServer(databasePath, allowedOrigin, modelExists) {
  const database = new DatabaseSync(databasePath);
  database.exec(`
    PRAGMA journal_mode = DELETE;
    PRAGMA busy_timeout = 3000;
    CREATE TABLE IF NOT EXISTS comments (
      id INTEGER PRIMARY KEY,
      model TEXT NOT NULL,
      author TEXT NOT NULL,
      text TEXT NOT NULL,
      created_at TEXT NOT NULL
    ) STRICT;
    CREATE INDEX IF NOT EXISTS comments_model_id ON comments (model, id DESC);
    CREATE INDEX IF NOT EXISTS comments_time ON comments (created_at);
  `);
  const list = database.prepare(`
    SELECT id, author, text, created_at AS createdAt FROM comments
    WHERE model = ? ORDER BY id DESC LIMIT 100
  `);
  const recent = database.prepare(
    "SELECT COUNT(*) AS count FROM comments WHERE created_at >= ?",
  );
  const insert = database.prepare(
    "INSERT INTO comments (model, author, text, created_at) VALUES (?, ?, ?, ?)",
  );

  const server = createServer(
    { requestTimeout: 15000, maxHeaderSize: maxBody },
    async (request, response) => {
      try {
        const url = new URL(request.url, "http://localhost");
        if (url.pathname === "/healthz" && request.method === "GET") {
          database.prepare("SELECT 1").get();
          return json(response, 200, { status: "ok" });
        }
        if (url.pathname !== "/comments") return json(response, 404, { error: "Not found." });
        const model = url.searchParams.get("model");
        if (!modelKeyPattern.test(model || ""))
          return json(response, 400, { error: "Invalid splat." });
        if (request.method === "GET") return json(response, 200, list.all(model).reverse());

        if (request.method !== "POST") {
          response.setHeader("Allow", "GET, POST");
          return json(response, 405, { error: "Method not allowed." });
        }
        if (request.headers.origin !== allowedOrigin) {
          return json(response, 403, { error: "Post comments from the splat viewer." });
        }
        if (request.headers["content-type"]?.split(";")[0].trim() !== "application/json") {
          return json(response, 415, { error: "Expected a JSON comment." });
        }
        if (!(await modelExists(model))) {
          return json(response, 404, { error: "That splat is unavailable in the viewer." });
        }
        const body = await readJson(request);
        if (body.status) return json(response, body.status, { error: body.error });
        const text = typeof body.data?.text === "string" ? body.data.text.trim() : "";
        const author = typeof body.data?.author === "string" ? body.data.author.trim() : "";
        if (
          !text ||
          text.length > 2000 ||
          author.length > 64 ||
          /[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(author + text)
        ) {
          return json(response, 400, {
            error: "Enter a comment of up to 2,000 characters and a name of up to 64.",
          });
        }
        const now = Date.now();
        if (recent.get(new Date(now - 60000).toISOString()).count >= postsPerMinute) {
          return json(response, 429, {
            error: "The comment limit was reached. Try again later.",
          });
        }
        const createdAt = new Date(now).toISOString();
        const { lastInsertRowid: id } = insert.run(model, author, text, createdAt);
        return json(response, 201, { id, author, text, createdAt });
      } catch (error) {
        console.error(error);
        if (!response.headersSent)
          json(response, 500, { error: "Comments are temporarily unavailable." });
      }
    },
  );
  server.on("close", () => database.close());
  return server;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const server = createCommentServer(
    process.env.COMMENTS_DB || "/comments/comments.sqlite",
    process.env.PUBLIC_ORIGIN || "https://map-ihv-cenic.nrp-nautilus.io",
    catalogModelLookup(
      process.env.SPLAT_CATALOG_URL ||
        "http://splat-review.ihv-cenic.svc.cluster.local:8080/splats/direction-trials.js",
    ),
  );
  server.listen(Number(process.env.PORT || 8081), "0.0.0.0");
  process.on("SIGTERM", () => server.close());
}
