import { getMigrations } from "better-auth/db/migration";

import { prepareAccountIssuerMigration } from "./account_issuer_migration.js";
import { authOptions } from "./auth_options.js";
import { pool } from "./config.js";

try {
  await pool.query("create schema if not exists auth");
  await prepareAccountIssuerMigration(pool);
  const { runMigrations } = await getMigrations(authOptions);
  await runMigrations();
  await prepareAccountIssuerMigration(pool);
} finally {
  await pool.end();
}
