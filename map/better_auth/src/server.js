import { serve } from "@hono/node-server";
import { Hono } from "hono";

import { auth } from "./auth.js";

const app = new Hono();

app.get("/healthz", (context) => context.json({ status: "ok" }));
app.on(["GET", "POST"], "/api/auth/*", (context) => auth.handler(context.req.raw));

serve({
  fetch: app.fetch,
  port: Number(process.env.PORT || "3000"),
});
