import { serve } from "@hono/node-server";
import { Hono } from "hono";

import { auth } from "./auth.js";
import { config } from "./config.js";
import { coreOAuthCallbackUrl } from "./oauth_callback.js";

const app = new Hono();

app.get("/healthz", (context) => context.json({ status: "ok" }));
app.get("/api/auth/oauth2/callback/:provider", (context) =>
  context.redirect(coreOAuthCallbackUrl(context.req.url, config.baseURL), 307),
);
app.on(["GET", "POST"], "/api/auth/*", (context) => auth.handler(context.req.raw));

serve({
  fetch: app.fetch,
  port: Number(process.env.PORT || "3000"),
});
