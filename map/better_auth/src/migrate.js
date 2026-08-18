import { getMigrations } from "better-auth/db/migration";

import { auth } from "./auth.js";
import { prepareAccountIssuerMigration } from "./account_issuer_migration.js";
import { pool } from "./config.js";

await pool.query("create schema if not exists auth");
await prepareAccountIssuerMigration(pool);
const { runMigrations } = await getMigrations(auth.options);
await runMigrations();
await pool.end();
