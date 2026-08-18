const LEGACY_ACCOUNT_ISSUERS = new Map([
  ["credential", "local:credential"],
  ["cilogon", "https://cilogon.org"],
]);

export async function prepareAccountIssuerMigration(pool) {
  await pool.query("alter table if exists auth.account add column if not exists issuer text");
  const { rows } = await pool.query(
    'select distinct "providerId" from auth.account where issuer is null',
  );

  for (const row of rows) {
    const providerId = row.providerId;
    const issuer = LEGACY_ACCOUNT_ISSUERS.get(providerId);
    if (!issuer) {
      throw new Error(`No legacy account issuer mapping exists for provider: ${providerId}`);
    }
    await pool.query(
      'update auth.account set issuer = $1 where issuer is null and "providerId" = $2',
      [issuer, providerId],
    );
  }

  await pool.query("alter table if exists auth.account alter column issuer set not null");
}
