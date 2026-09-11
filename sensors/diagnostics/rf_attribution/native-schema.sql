BEGIN READ ONLY;
SELECT column_name,data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='event_up';
SELECT min(captured_at),max(captured_at),count(*) FROM ihv_archive.gateway_frames;
SELECT min(captured_at),max(captured_at),count(*) FROM ihv_archive.application_events;
ROLLBACK;
