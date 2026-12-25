-- For a database made by an earlier deploy/postgres/init/01-roles.sh. Run it once, as a superuser,
-- connected to the KazSocial database, then run the migrate step (the image's migrate role, or
-- scripts/migrate_database.py from a checkout):
--
--   psql -v ON_ERROR_STOP=1 --username postgres --dbname kazsocial -f upgrade-roles.sql
--
-- It takes away the default grants that reached every table the owner made, the shared identity
-- tables among them, and lets the owner prepare the application's role. The migrate step then
-- takes back what those grants left on existing tables. It also makes the pg_trgm extension, which
-- the migrate step needs and the owner may not make.

create extension if not exists pg_trgm;

alter default privileges for role kazsocial_owner in schema public
    revoke select, insert, update, delete on tables from kazsocial_app;
alter default privileges for role kazsocial_owner in schema public
    revoke usage, select on sequences from kazsocial_app;
alter default privileges for role kazsocial_owner in schema public
    revoke execute on functions from kazsocial_app;

alter role kazsocial_owner createrole;
grant kazsocial_app to kazsocial_owner with admin true, inherit false, set false;
grant usage on schema public to kazsocial_owner with grant option;
