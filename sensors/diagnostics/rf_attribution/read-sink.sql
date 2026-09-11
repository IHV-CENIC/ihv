BEGIN READ ONLY;
SET LOCAL statement_timeout = '30s';
COPY (SELECT dev_eui,observed_at_ns,f_cnt,sources FROM chirpstack.uplinks WHERE observed_at >= timestamptz '2026-09-06 18:46:58.971720+00' AND observed_at < timestamptz '2026-09-09 18:46:58.971720+00' AND observed_at_ns >= (extract(epoch from timestamptz '2026-09-06 18:46:58.971720+00')*1000000000)::bigint AND observed_at_ns < (extract(epoch from timestamptz '2026-09-09 18:46:58.971720+00')*1000000000)::bigint ORDER BY dev_eui, observed_at_ns) TO STDOUT WITH CSV HEADER;
ROLLBACK;
