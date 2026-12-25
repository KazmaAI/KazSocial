#!/bin/sh
# Database roles for KazSocial, run once by the Postgres image when the data directory is created.
#
#   kazsocial_owner       owns the schema; only the migrate step signs in as it. It may create roles,
#                      because the migrate step makes the application's role.
#   kazsocial_app         every other process; owns nothing and has no BYPASSRLS, so row security
#                      (enabled and forced on every tenant table) applies to all it does.
#   kazsocial_dispatcher  claims due work across tenants (jobs, events, schedules, deliveries) and hands
#                      out (tenant_id, id) pairs; each item then runs as kazsocial_app, bound to its tenant.
#
# This script does not make kazsocial_app and grants it no table. After every install and upgrade the
# migrate step (the image's migrate role, or scripts/migrate_database.py) applies the migrations as
# the owner and then makes or updates kazsocial_app with exactly the supported rights
# (kazsocial.composition.prepare_runtime_role). A default grant here would reach the shared identity
# tables, and that step refuses a role that has one.
#
# A database made by an earlier version of this script is changed once with ../upgrade-roles.sql.
#
# The dispatcher gets no table privileges here.
#
# Passwords are read by psql from the secret files under /run/secrets; they never appear on a command
# line or in the environment.
set -eu

psql -v ON_ERROR_STOP=1 --username postgres --dbname "$POSTGRES_DB" <<'SQL'
\set owner_pw `tr -d '\r\n' < /run/secrets/kazsocial_owner_db_password`
\set dispatcher_pw `tr -d '\r\n' < /run/secrets/kazsocial_dispatcher_db_password`
select current_database() as dbname \gset

create role kazsocial_owner login createrole password :'owner_pw';
create role kazsocial_dispatcher login password :'dispatcher_pw' bypassrls;
\unset owner_pw
\unset dispatcher_pw

create extension if not exists vector;
-- People are searched with it. The owner may not make it: it has no CREATE on the database.
create extension if not exists pg_trgm;

grant connect on database :"dbname" to kazsocial_owner, kazsocial_dispatcher;
grant usage, create on schema public to kazsocial_owner;
grant usage on schema public to kazsocial_owner with grant option;
grant usage on schema public to kazsocial_dispatcher;
SQL
