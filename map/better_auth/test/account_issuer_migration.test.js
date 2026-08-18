import assert from "node:assert/strict";
import test from "node:test";

import { prepareAccountIssuerMigration } from "../src/account_issuer_migration.js";

test("backfills the Better Auth 1.7 issuer for legacy account providers", async () => {
  const queries = [];
  const pool = {
    async query(statement, parameters) {
      queries.push([statement, parameters]);
      if (statement.startsWith("select distinct")) {
        return { rows: [{ providerId: "credential" }, { providerId: "cilogon" }] };
      }
      return { rows: [] };
    },
  };

  await prepareAccountIssuerMigration(pool);

  assert.deepEqual(queries, [
    ["alter table if exists auth.account add column if not exists issuer text", undefined],
    ['select distinct "providerId" from auth.account where issuer is null', undefined],
    [
      'update auth.account set issuer = $1 where issuer is null and "providerId" = $2',
      ["local:credential", "credential"],
    ],
    [
      'update auth.account set issuer = $1 where issuer is null and "providerId" = $2',
      ["https://cilogon.org", "cilogon"],
    ],
    ["alter table if exists auth.account alter column issuer set not null", undefined],
  ]);
});

test("fails closed for an unmapped legacy provider", async () => {
  const pool = {
    async query(statement) {
      if (statement.startsWith("select distinct")) {
        return { rows: [{ providerId: "unexpected" }] };
      }
      return { rows: [] };
    },
  };

  await assert.rejects(
    prepareAccountIssuerMigration(pool),
    /No legacy account issuer mapping exists for provider: unexpected/,
  );
});
