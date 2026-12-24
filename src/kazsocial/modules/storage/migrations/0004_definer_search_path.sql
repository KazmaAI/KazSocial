-- 0004_definer_search_path: a function that runs as the owner reads real tables.
--
-- PostgreSQL searches a session's temporary tables before every schema that a
-- search path names, unless the path names pg_temp itself. These two run as the
-- owner, so a caller's temporary "tenants" would have answered for the real one.
-- pg_temp is named last.

alter function kazsocial_tenant_ids() set search_path = public, pg_temp;
alter function kazsocial_tenant_active(uuid) set search_path = public, pg_temp;
