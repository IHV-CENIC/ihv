-- Rebuild only the verified invalid audit index outside a transaction.
-- Preserve normal table writes through the concurrent index operation.
REINDEX INDEX CONCURRENTLY chirpstack.chirpstack_alert_delivery_received_idx;
