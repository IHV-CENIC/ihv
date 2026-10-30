import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import test from "node:test";

const sourceRoot = process.env.IHV_AUTH_TEST_SOURCE_ROOT;
const migrationUrl =
  process.env.IHV_AUTH_TEST_MIGRATION_MODULE ||
  (sourceRoot
    ? pathToFileURL(`${sourceRoot}/account_issuer_migration.js`).href
    : new URL("../src/account_issuer_migration.js", import.meta.url).href);
const { prepareAccountIssuerMigration } = await import(migrationUrl);

test("preserves a connection failure without starting migration", async () => {
  const failure = new Error("connection unavailable");
  await assert.rejects(
    prepareAccountIssuerMigration({
      async connect() {
        throw failure;
      },
    }),
    (error) => error === failure,
  );
});

test("rolls back and releases its connection when database inspection fails", async () => {
  const failure = new Error("inspection unavailable");
  const events = [];
  const client = {
    async query(sql) {
      if (sql === "begin" || sql === "rollback") {
        events.push(sql);
        return { rows: [] };
      }
      throw failure;
    },
    release() {
      events.push("release");
    },
  };
  await assert.rejects(
    prepareAccountIssuerMigration({ connect: async () => client }),
    (error) => error === failure,
  );
  assert.deepEqual(events, ["begin", "rollback", "release"]);
});

const databaseUrl = process.env.IHV_AUTH_MIGRATION_TEST_DATABASE_URL;
test("PostgreSQL legacy account migration contracts", { skip: !databaseUrl }, async (t) => {
  const url = new URL(databaseUrl);
  assert.ok(["127.0.0.1", "localhost"].includes(url.hostname));
  assert.ok(url.pathname.startsWith("/ihv_auth_migration_control"));
  const require = createRequire(
    sourceRoot ? `${sourceRoot}/../package.json` : import.meta.url,
  );
  const { Pool } = require("pg");
  const pool = new Pool({ connectionString: databaseUrl, max: 2 });
  t.after(async () => {
    await pool.end();
  });
  const reset = () => pool.query("drop schema if exists auth cascade; create schema auth");
  const legacy = async () => {
    await reset();
    await pool.query(`create table auth.account (
      id text primary key, "providerId" text not null, "accountId" text not null,
      "userId" text not null, issuer text not null);
      create unique index "account_issuer_accountId_uidx" on auth.account (issuer,"accountId");
      insert into auth.account values ('legacy','credential','subject','user','local:credential')`);
  };
  const rows = async () => (await pool.query("select * from auth.account order by id")).rows;
  const requiredIssuer = async () =>
    (
      await pool.query(`select is_nullable from
    information_schema.columns where table_schema='auth' and table_name='account' and column_name='issuer'`)
    ).rows[0]?.is_nullable === "NO";

  await t.test("fresh installations do not invent a legacy account table", async () => {
    await reset();
    await prepareAccountIssuerMigration(pool);
    assert.equal(
      (await pool.query("select to_regclass('auth.account') as relation")).rows[0].relation,
      null,
    );
  });
  await t.test(
    "preserves existing values and accepts accounts without an issuer",
    async () => {
      await legacy();
      const before = await rows();
      await prepareAccountIssuerMigration(pool);
      assert.deepEqual(await rows(), before);
      assert.equal(await requiredIssuer(), false);
      await pool.query(`insert into auth.account (id,"providerId","accountId","userId")
      values ('new','credential','new-subject','new-user')`);
      assert.equal((await rows()).find((row) => row.id === "new").issuer, null);
    },
  );
  await t.test(
    "keeps provider identities separate while rejecting duplicate provider keys",
    async () => {
      await legacy();
      await prepareAccountIssuerMigration(pool);
      await pool.query(`insert into auth.account values
      ('a','provider-a','shared-subject','a','shared-issuer'),
      ('b','provider-b','shared-subject','b','shared-issuer')`);
      await assert.rejects(
        pool.query(`insert into auth.account values
      ('duplicate','provider-a','shared-subject','other','another-issuer')`),
        (error) => error.code === "23505",
      );
    },
  );
  await t.test(
    "rejects ambiguous existing keys before changing constraints or values",
    async () => {
      await legacy();
      await pool.query(`insert into auth.account values
      ('ambiguous','credential','subject','different-user','another-issuer')`);
      const before = await rows();
      await assert.rejects(
        prepareAccountIssuerMigration(pool),
        /[Dd]uplicate.*providerId.*accountId/,
      );
      assert.deepEqual(await rows(), before);
      assert.equal(await requiredIssuer(), true);
    },
  );
  await t.test("reruns preserve new null issuers and all account values", async () => {
    await legacy();
    await prepareAccountIssuerMigration(pool);
    await pool.query(`insert into auth.account (id,"providerId","accountId","userId")
      values ('new','credential','new-subject','new-user')`);
    const before = await rows();
    await prepareAccountIssuerMigration(pool);
    assert.deepEqual(await rows(), before);
  });
  await t.test("rejects an unexpected index with the legacy migration name", async () => {
    await legacy();
    await pool.query(`drop index auth."account_issuer_accountId_uidx";
      create unique index "account_issuer_accountId_uidx" on auth.account ("userId")`);
    const before = await rows();
    await assert.rejects(prepareAccountIssuerMigration(pool), /[Uu]nexpected.*index/);
    assert.deepEqual(await rows(), before);
    assert.equal(await requiredIssuer(), true);
  });
});
