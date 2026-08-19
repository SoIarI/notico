-- install.store_id (Ewity's per-install tenant identifier) is required as
-- the X-Ewity-Store header on every outbound apps-v1 API call made on a
-- merchant's behalf (register session detail, stock listing). Captured
-- from the app.installed webhook envelope.

alter table merchants add column install_store_id text;
