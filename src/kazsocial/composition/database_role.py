"""The database role the runtime connects as."""

from __future__ import annotations

import re

from kazsocial.kernel.errors import ConfigError


_ROLE_NAME = re.compile(r"(?!pg_)[a-z_][a-z0-9_]{0,62}")


#: Tables that belong to no organisation and hold what only the owner reads:
#: people's addresses, how they sign in and their sessions.
_OWNER_ONLY = "users, user_identities, user_credentials, user_sessions"


def _no_shared_writes(name: str) -> str:
    """Take every write from each table with no ``tenant_id``.

    Such a table is shared by every organisation: the catalogue of rules and
    floors, the private kinds, the applied migrations. Only the owner writes
    one, and a table added later is covered without being named here.
    """
    return (
        "do $$ declare shared regclass; begin for shared in "
        "select c.oid from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'public' and c.relkind in ('r', 'p') and not exists ("
        "select 1 from pg_attribute a where a.attrelid = c.oid "
        "and a.attname = 'tenant_id' and not a.attisdropped) loop "
        f"execute format('revoke insert, update, delete on %s from {name}', shared); "
        "end loop; end $$"
    )


def _still_narrow(name: str) -> str:
    """Fail when the role would still reach what it must not.

    A revoke takes back only what was granted to the role itself. PostgreSQL
    gives a role more than that: through another role it inherits from or may
    ``set role`` to, to everyone, on single columns, by owning an object, and by
    default privileges on tables made later. So every role this one is a member
    of, itself included, is asked in turn. A view or a foreign table reads with
    rights of its own, so any reach to one is too much.
    """
    owner_only = ", ".join(f"'{table.strip()}'" for table in _OWNER_ONLY.split(","))
    member = f"pg_has_role('{name}', r.oid, 'member')"
    shared = (
        "not exists (select 1 from pg_attribute a where a.attrelid = c.oid "
        "and a.attname = 'tenant_id' and not a.attisdropped)"
    )
    own_schema = (
        "n.nspname not in ('pg_catalog', 'information_schema') "
        "and not starts_with(n.nspname, 'pg_toast') and not starts_with(n.nspname, 'pg_temp')"
    )
    reaches = (
        # An attribute or a predefined role that no grant on a table shows.
        f"select 1 from pg_roles r where {member} and (r.rolsuper or r.rolbypassrls "
        "or r.rolcreaterole or r.rolreplication or starts_with(r.rolname, 'pg_'))",
        # Ownership of anything: an owner grants to itself and lifts row security.
        f"select 1 from pg_roles r join pg_shdepend d on d.refobjid = r.oid where {member} "
        "and d.refclassid = 'pg_authid'::regclass and d.deptype = 'o' and d.dbid in "
        "(0, (select oid from pg_database where datname = current_database()))",
        # A table or a schema made later would be granted before the next call here.
        "select 1 from pg_default_acl d cross join lateral aclexplode(d.defaclacl) x "
        "where d.defaclobjtype in ('r', 'n') and case when x.grantee = 0 then true "
        f"else pg_has_role('{name}', x.grantee, 'member') end",
        f"select 1 from pg_roles r where {member} "
        "and has_database_privilege(r.oid, current_database(), 'create')",
        f"select 1 from pg_roles r cross join pg_namespace n where {member} "
        f"and {own_schema} and has_schema_privilege(r.oid, n.oid, 'create')",
        "select 1 from pg_roles r cross join pg_class c "
        f"join pg_namespace n on n.oid = c.relnamespace where {member} and ("
        "n.nspname = 'public' and c.relkind in ('r', 'p') and ("
        "has_table_privilege(r.oid, c.oid, 'truncate, trigger') "
        f"or (c.relname in ({owner_only}) and ("
        "has_table_privilege(r.oid, c.oid, 'select, insert, update, delete, references') "
        "or has_any_column_privilege(r.oid, c.oid, 'select, insert, update, references'))) "
        f"or ({shared} and ("
        "has_table_privilege(r.oid, c.oid, 'insert, update, delete') "
        "or has_any_column_privilege(r.oid, c.oid, 'insert, update')))) "
        f"or {own_schema} and c.relkind in ('v', 'm', 'f') "
        "and not exists (select 1 from pg_depend e where e.classid = 'pg_class'::regclass "
        "and e.objid = c.oid and e.deptype = 'e') "
        "and not coalesce((select o.option_value::boolean from pg_options_to_table("
        "c.reloptions) o where o.option_name = 'security_invoker'), false) "
        "and (has_table_privilege(r.oid, c.oid, 'select, insert, update, delete') "
        "or has_any_column_privilege(r.oid, c.oid, 'select, insert, update')))",
    )
    found = " or ".join(f"exists ({query})" for query in reaches)
    return (
        f"do $$ begin if {found} "
        "then raise exception 'the runtime role reaches too much'; end if; end $$"
    )


async def prepare_runtime_role(migrations: object, name: str, password: str) -> None:
    """Create, or update, the database role the runtime connects as.

    *migrations* is the migrator connected as the database's owner. The role can
    log in, is no superuser and does not bypass row security. It may read and
    write the tables and call the functions that exist now, so call this again
    after an upgrade. A table that belongs to no organisation it may only read,
    and it has no right at all on users, their identities, credentials and
    sessions: identity reaches them through narrow functions. The owner and a
    superuser are never turned into it. The whole change is one transaction, and
    a role that would still reach those tables through another role is refused.

    Refusals carry no statement: a statement here holds the password.
    """
    if _ROLE_NAME.fullmatch(name) is None:
        raise ConfigError(
            "A role name is a-z, 0-9 and _, and does not start with pg_. "
            "اسم الدور من a-z و0-9 و_ ولا يبدأ بـ pg_."
        )
    if not password or "\\" in password or "\0" in password:
        raise ConfigError(
            "The password is empty or holds a backslash. كلمة المرور فارغة أو فيها شرطة مائلة."
        )
    quoted = "'" + password.replace("'", "''") + "'"
    state = await migrations.fetch_text(
        "select case when r.rolsuper or r.rolname = current_user or pg_has_role("
        "r.oid, (select relowner from pg_class where oid = 'tenants'::regclass), 'member') "
        "then 'owner' when r.rolbypassrls then 'bypass' else 'role' end "
        f"from pg_roles r where r.rolname = '{name}'"
    )
    if state == "owner":
        raise ConfigError(
            "That role owns the database. The runtime needs its own. "
            "هذا الدور يملك قاعدة البيانات، ووقت التشغيل يحتاج دوره الخاص."
        )
    change = "alter" if state in ("role", "bypass") else "create"
    # Only a superuser may name these attributes on a role that exists, so an
    # owner who is none names them when there is something to take away, and is
    # refused if it may not.
    superuser = await migrations.fetch_text(
        "select rolsuper from pg_roles where rolname = current_user")
    attributes = (
        "" if state == "role" and superuser != "t" else " nosuperuser nobypassrls"
    )
    # One transaction: the grant on every table is never seen without what takes
    # the shared and the owner's tables back, and a change that stops in the
    # middle leaves the role as it was.
    statements = (
        "begin",
        f"{change} role {name} login password {quoted}{attributes}",
        f"grant usage on schema public to {name}",
        f"grant select, insert, update, delete on all tables in schema public to {name}",
        f"grant execute on all functions in schema public to {name}",
        # Only a migration calls it: it changes what a table does.
        f"revoke all on function kazsocial_keep_copy(regclass, text[]) from {name}",
        _no_shared_writes(name),
        f"revoke all on {_OWNER_ONLY} from {name}",
        _still_narrow(name),
        "commit",
    )
    try:
        await migrations.execute(";\n".join(statements))
    except Exception:
        raise ConfigError(
            "The runtime's role could not be prepared, and nothing was changed. "
            "تعذر إعداد دور وقت التشغيل، ولم يتغير شيء."
        ) from None
