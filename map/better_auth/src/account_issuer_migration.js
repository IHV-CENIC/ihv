// Better Auth 1.7.3+ uses providerId/accountId and no longer writes issuer.
// Keep historical issuer values while replacing only the obsolete constraints.
export async function prepareAccountIssuerMigration(pool) {
  const client = await pool.connect();
  try {
    await client.query("begin");
    await client.query("set local lock_timeout = '3s'");
    await client.query("set local statement_timeout = '15s'");
    const { rows: tables } = await client.query(
      "select to_regclass('auth.account') as relation",
    );
    if (tables[0].relation) {
      await client.query("lock table auth.account in access exclusive mode");
      const { rows: duplicates } = await client.query(`select 1 from auth.account
        group by "providerId", "accountId" having count(*) > 1 limit 1`);
      if (duplicates.length) {
        throw new Error("Duplicate providerId/accountId keys require manual account review.");
      }
      const { rows: indexes } = await client.query(`select c.relname as name,
        i.indrelid = 'auth.account'::regclass as matches_table,
        i.indisunique and i.indisvalid and i.indisready as is_unique,
        i.indpred is null and i.indexprs is null as is_complete,
        a.amname as method,
        array(select att.attname::text from unnest(i.indkey) with ordinality k(num, pos)
          left join pg_attribute att on att.attrelid=i.indrelid and att.attnum=k.num
          order by k.pos) as columns
        from pg_class c join pg_namespace n on n.oid=c.relnamespace
        join pg_index i on i.indexrelid=c.oid join pg_am a on a.oid=c.relam
        where n.nspname='auth' and c.relname in
          ('account_issuer_accountId_uidx', 'account_providerId_accountId_uidx')`);
      for (const index of indexes) {
        const expected =
          index.name === "account_issuer_accountId_uidx"
            ? ["issuer", "accountId"]
            : ["providerId", "accountId"];
        if (
          !index.matches_table ||
          !index.is_unique ||
          !index.is_complete ||
          index.method !== "btree" ||
          JSON.stringify(index.columns) !== JSON.stringify(expected)
        ) {
          throw new Error(`Unexpected account index definition: ${index.name}`);
        }
      }
      if (!indexes.some((index) => index.name === "account_providerId_accountId_uidx")) {
        await client.query(`create unique index "account_providerId_accountId_uidx"
          on auth.account ("providerId", "accountId")`);
      }
      if (indexes.some((index) => index.name === "account_issuer_accountId_uidx")) {
        await client.query('drop index auth."account_issuer_accountId_uidx"');
      }
      const { rows: issuer } = await client.query(`select 1 from information_schema.columns
        where table_schema='auth' and table_name='account' and column_name='issuer'`);
      if (issuer.length) {
        await client.query("alter table auth.account alter column issuer drop not null");
      }
    }
    await client.query("commit");
  } catch (error) {
    // Preserve the original failure even if the connection also fails during rollback.
    await client.query("rollback").catch(() => {});
    throw error;
  } finally {
    client.release();
  }
}
