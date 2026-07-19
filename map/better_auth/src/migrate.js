import { getMigrations } from "better-auth/db/migration";

import { auth } from "./auth.js";
import { pool } from "./config.js";

await pool.query("create schema if not exists auth");
const { runMigrations } = await getMigrations(auth.options);
await runMigrations();
await pool.end();
