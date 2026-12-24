#!/bin/sh
# Database roles for KazSocial, run once by the Postgres image when the data directory is created.
#
#   kazsocial_owner       owns the schema; only the migrate step signs in as it.
#   kazsocial_app         every other process; owns nothing and has no BYPASSRLS, so row security
#                      (enabled and forced on every tenant table) applies to all it does.
#   kazsocial_dispatcher  claims due work across tenants (jobs, events, schedules, deliveries) and hands
#                      out (tenant_id, id) pairs; each item then runs as kazsocial_app, bound to its tenant.
#
# The dispatcher gets no table privileges here: the migrate step grants it only the columns the claim
# queries read and write, once the tables exist.
#
# Passwords are read by psql from the secret files under /run/secrets; they never appear on a command
# line or in the environment.
set -eu

psql -v ON_ERROR_STOP=1 --username postgres --dbname "$POSTGRES_DB" <<'SQL'
\set owner_pw `tr -d '\r\n' < /run/secrets/kazsocial_owner_db_password`
\set app_pw `tr -d '\r\n' < /run/secrets/kazsocial_app_db_password`
\set dispatcher_pw `tr -d '\r\n' < /run/secrets/kazsocial_dispatcher_db_password`
select current_database() as dbname \gset

create role kazsocial_owner login password :'owner_pw';
create role kazsocial_app login password :'app_pw' nobypassrls;
create role kazsocial_dispatcher login password :'dispatcher_pw' bypassrls;
\unset owner_pw
\unset app_pw
\unset dispatcher_pw

create extension if not exists vector;

grant connect on database :"dbname" to kazsocial_owner, kazsocial_app, kazsocial_dispatcher;
grant usage, create on schema public to kazsocial_owner;
grant usage on schema public to kazsocial_app, kazsocial_dispatcher;

alter default privileges for role kazsocial_owner in schema public
    grant select, insert, update, delete on tables to kazsocial_app;
alter default privileges for role kazsocial_owner in schema public
    grant usage, select on sequences to kazsocial_app;
alter default privileges for role kazsocial_owner in schema public
    grant execute on functions to kazsocial_app;
SQL
