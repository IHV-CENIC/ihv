-- Build outside a transaction on the verified active Map database.
-- Keep normal writes available while adding the bounded audit-query index.
CREATE INDEX CONCURRENTLY chirpstack_alert_delivery_received_idx
ON chirpstack.events (received_at DESC)
WHERE event_type = 'alert_delivery';
