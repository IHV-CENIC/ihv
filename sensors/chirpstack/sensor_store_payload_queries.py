"""Own canonical payload SQL shared by detailed values and multiset digests.

Expressions use the fixed table aliases in these queries. Only static fragments
are composed here; readers bind all device, key, and time parameters separately.
"""

_THINGSBOARD_CANONICAL_VALUE = """
CASE
  WHEN kd.key LIKE 'data_messages_0_%%Version'
    AND t.dbl_v IS NOT NULL THEN
    's:' || length(trim_scale(t.dbl_v::numeric)::text)::text || ':'
      || trim_scale(t.dbl_v::numeric)::text
  WHEN kd.key LIKE 'data_messages_0_%%Version'
    AND t.long_v IS NOT NULL THEN
    's:' || length(t.long_v::text)::text || ':' || t.long_v::text
  WHEN t.dbl_v IS NOT NULL
    THEN 'n:' || trim_scale(t.dbl_v::numeric)::text
  WHEN t.long_v IS NOT NULL
    THEN 'n:' || trim_scale(t.long_v::numeric)::text
  WHEN t.str_v IS NOT NULL AND kd.key IN (
    'data_sum', 'data_data_sum', 'data_datas_sum'
  ) THEN
    's:' || length(regexp_replace(
      t.str_v, '[[:space:]]', '', 'g'
    ))::text || ':' || regexp_replace(
      t.str_v, '[[:space:]]', '', 'g'
    )
  WHEN t.str_v IS NOT NULL AND kd.key = 'data_payload' THEN
    's:' || length(upper(trim(t.str_v)))::text || ':'
      || upper(trim(t.str_v))
  WHEN t.str_v IS NOT NULL
    THEN 's:' || length(t.str_v)::text || ':' || t.str_v
  WHEN t.bool_v IS NOT NULL
    THEN 'b:' || t.bool_v::text
  WHEN t.json_v IS NOT NULL
    THEN 'j:' || t.json_v::jsonb::text
END
""".strip()


_POSTGRES_CANONICAL_VALUE = """
CASE jsonb_typeof(field.value)
  WHEN 'number'
    THEN CASE
      WHEN field.key LIKE 'messages_0_%%Version' THEN
        's:' || length(trim_scale(
          (field.value #>> '{}')::numeric
        )::text)::text || ':' || trim_scale(
          (field.value #>> '{}')::numeric
        )::text
      ELSE 'n:' || trim_scale(
        (field.value #>> '{}')::numeric
      )::text
    END
  WHEN 'string' THEN CASE
    WHEN field.key IN ('sum', 'data_sum', 'datas_sum') THEN
      's:' || length(regexp_replace(
        field.value #>> '{}', '[[:space:]]', '', 'g'
      ))::text || ':' || regexp_replace(
        field.value #>> '{}', '[[:space:]]', '', 'g'
      )
    WHEN field.key = 'payload' THEN
      's:' || length(upper(trim(
        field.value #>> '{}'
      )))::text || ':' || upper(trim(field.value #>> '{}'))
    ELSE 's:' || length(field.value #>> '{}')::text || ':'
      || (field.value #>> '{}')
  END
  WHEN 'boolean'
    THEN 'b:' || (field.value #>> '{}')
  ELSE 'j:' || field.value::text
END
""".strip()


_FRAME_VALUE_DIGEST_SUMMARY = """
SELECT key_name, count(*),
       md5(
           count(*)::text || ':' ||
           sum((
             ('x' || substr(md5(value), 1, 16))::bit(64)::bigint
           )::numeric)::text
           || ':' ||
           sum((
             ('x' || substr(md5(value), 17, 16))::bit(64)::bigint
           )::numeric)::text
       )
FROM frame_values
GROUP BY key_name
ORDER BY key_name
""".strip()


THINGSBOARD_PAYLOAD_DIGESTS = f"""
WITH counters AS (
    SELECT ts, COALESCE(long_v, dbl_v::bigint) AS frame_counter
    FROM ts_kv
    WHERE entity_id = %s AND key = %s AND ts >= %s AND ts < %s
), payload AS (
    SELECT CASE
             WHEN kd.key = 'data_sum' THEN 'data_data_sum'
             ELSE kd.key
           END AS key_name,
           t.ts,
           {_THINGSBOARD_CANONICAL_VALUE} AS canonical_value
    FROM ts_kv t
    JOIN key_dictionary kd ON kd.key_id = t.key
    WHERE t.entity_id = %s AND t.ts >= %s AND t.ts < %s
      AND t.key = ANY(%s)
), frame_values AS (
    SELECT p.key_name,
           c.frame_counter::text || chr(31) || p.canonical_value AS value
    FROM payload p
    JOIN counters c USING (ts)
    WHERE p.canonical_value IS NOT NULL
)
{_FRAME_VALUE_DIGEST_SUMMARY}
"""


POSTGRES_PAYLOAD_DIGESTS = f"""
WITH payload AS (
    SELECT CASE
             WHEN field.key = 'sum' THEN 'data_data_sum'
             ELSE 'data_' || field.key
           END AS key_name,
           u.observed_at_ns, u.f_cnt,
           {_POSTGRES_CANONICAL_VALUE} AS canonical_value
    FROM chirpstack.uplinks u
    CROSS JOIN LATERAL jsonb_each(u.object) AS field
    WHERE u.dev_eui = %s
      AND u.observed_at_ns >= %s AND u.observed_at_ns < %s
      AND u.f_cnt IS NOT NULL
      AND u.sources @> ARRAY['influxdb']::text[]
      AND jsonb_typeof(field.value) IN ('number', 'string', 'boolean')
), frame_values AS (
    SELECT key_name,
           f_cnt::text || chr(31) || canonical_value AS value
    FROM payload
)
{_FRAME_VALUE_DIGEST_SUMMARY}
"""


THINGSBOARD_PAYLOAD_VALUES = f"""
SELECT t.ts, COALESCE(counter.long_v, counter.dbl_v::bigint), kd.key,
       {_THINGSBOARD_CANONICAL_VALUE} AS canonical_value
FROM ts_kv t
JOIN key_dictionary kd ON kd.key_id = t.key
JOIN ts_kv counter
  ON counter.entity_id = t.entity_id
 AND counter.ts = t.ts
 AND counter.key = %s
WHERE t.entity_id = %s AND t.ts >= %s AND t.ts < %s
  AND t.key = ANY(%s)
ORDER BY t.ts, kd.key
"""


POSTGRES_PAYLOAD_VALUES = f"""
SELECT u.observed_at_ns / 1000000, u.f_cnt, field.key,
       {_POSTGRES_CANONICAL_VALUE} AS canonical_value
FROM chirpstack.uplinks u
CROSS JOIN LATERAL jsonb_each(u.object) AS field
WHERE u.dev_eui = %s
  AND u.observed_at_ns >= %s AND u.observed_at_ns < %s
  AND u.f_cnt IS NOT NULL
  AND u.sources @> ARRAY['influxdb']::text[]
  AND field.key = ANY(%s)
ORDER BY u.observed_at_ns, field.key
"""
