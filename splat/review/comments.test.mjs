import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { once } from "node:events";
import { test } from "node:test";
import { catalogModelLookup, createCommentServer } from "./comments.mjs";

const origin = "https://viewer.example";

const modelExists = (model) => ["bnorth-da3", "bnorth-pager", "bnorth"].includes(model);

async function listen(server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return new URL("/comments", `http://127.0.0.1:${server.address().port}`);
}

function close(server) {
  return new Promise((resolve) => server.close(resolve));
}

async function start(t) {
  const server = createCommentServer(":memory:", origin, modelExists);
  t.after(() => close(server));
  return listen(server);
}

function post(url, fields, requestingOrigin = origin) {
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: requestingOrigin },
    body: JSON.stringify(fields),
  });
}

test("adds plain-text comments to only the selected splat", async (t) => {
  const url = await start(t);
  url.search = "?model=bnorth-da3";
  const saved = await post(url, {
    author: " Reviewer ",
    text: "<script> compare these leaves",
  });
  assert.equal(saved.status, 201);
  const comment = await saved.json();
  assert.equal(comment.text, "<script> compare these leaves");
  assert.equal(comment.author, "Reviewer");
  assert.ok(Date.parse(comment.createdAt));
  assert.deepEqual(await (await fetch(url)).json(), [comment]);
  url.search = "?model=bnorth-pager";
  assert.deepEqual(await (await fetch(url)).json(), []);
});

test("rejects invalid identifiers, empty comments, oversized text and foreign origins", async (t) => {
  const url = await start(t);
  url.search = "?model=../escape";
  assert.equal((await fetch(url)).status, 400);
  url.search = "?model=bnorth";
  assert.equal((await post(url, { text: " " })).status, 400);
  assert.equal((await post(url, { text: "x".repeat(2001) })).status, 400);
  assert.equal((await post(url, { text: "x" }, "https://foreign.example")).status, 403);
  assert.equal((await post(url, { text: "x".repeat(10_000) })).status, 413);
  assert.deepEqual(await (await fetch(url)).json(), []);
});

test("allows comment writes only for real catalog keys", async (t) => {
  const url = await start(t);
  url.search = "?model=valid-format-but-unknown";
  assert.equal((await post(url, { text: "invalid key" })).status, 404);
  const lookup = catalogModelLookup(
    "data:text/javascript," +
      encodeURIComponent(`export const directionTrials = {
  known: {},
};`),
  );
  assert.equal(await lookup("known"), true);
  assert.equal(await lookup("elsewhere"), false);
});

test("comment persists across server restarts", async (t) => {
  // A fresh checkout has no tmp/, because Git tracks no file there.
  const scratch = fileURLToPath(new URL("../../tmp/", import.meta.url));
  mkdirSync(scratch, { recursive: true });
  const directory = mkdtempSync(scratch + ".comments-test-");
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const database = directory + "/comments.sqlite";
  const first = createCommentServer(database, origin, modelExists);
  const original = await listen(first);
  original.search = "?model=bnorth";
  try {
    assert.equal((await post(original, { text: "saved on disk" })).status, 201);
  } finally {
    await close(first);
  }
  const second = createCommentServer(database, origin, modelExists);
  const restarted = await listen(second);
  restarted.search = "?model=bnorth";
  try {
    const [comment] = await (await fetch(restarted)).json();
    assert.equal(comment.text, "saved on disk");
  } finally {
    await close(second);
  }
});
