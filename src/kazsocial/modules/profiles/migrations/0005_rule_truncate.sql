-- 0005_rule_truncate: TRUNCATE skips row triggers, so it is refused on its own.
-- The install check also compares the stored digest with the live rows.
-- The sets are small. The check is not cached: a setting the client can
-- set would let the client skip it.

create or replace function kazsocial_require_rules()
    returns void
    language plpgsql
    volatile
    as $$
declare
    stored text;
begin
    select digest into stored from profile_rule_installs;
    if not found then
        raise exception 'the rules are not installed. القواعد غير مثبتة.';
    end if;
    if stored is distinct from kazsocial_rules_digest() then
        raise exception 'the rules do not match what was installed. القواعد لا تطابق ما ثبت.';
    end if;
end;
$$;

create function kazsocial_guard_rule_truncate()
    returns trigger
    language plpgsql
    as $$
begin
    if not kazsocial_rules_from_installer() then
        raise exception
            'the rules are changed only by installing them. لا تغير القواعد إلا بتثبيتها.';
    end if;
    return null;
end;
$$;

create trigger profile_locks_truncate before truncate on profile_locks
    for each statement execute function kazsocial_guard_rule_truncate();
create trigger profile_module_requires_truncate before truncate on profile_module_requires
    for each statement execute function kazsocial_guard_rule_truncate();
create trigger setting_bounds_truncate before truncate on setting_bounds
    for each statement execute function kazsocial_guard_rule_truncate();
create trigger public_actions_truncate before truncate on public_actions
    for each statement execute function kazsocial_guard_rule_truncate();
create trigger profile_rule_installs_truncate before truncate on profile_rule_installs
    for each statement execute function kazsocial_guard_rule_truncate();
create trigger profile_modules_truncate before truncate on profile_modules
    for each statement execute function kazsocial_guard_rule_truncate();
create trigger profile_options_truncate before truncate on profile_options
    for each statement execute function kazsocial_guard_rule_truncate();
create trigger profile_installs_truncate before truncate on profile_installs
    for each statement execute function kazsocial_guard_rule_truncate();

-- A profile row is written by applying a profile. TRUNCATE is the statement above.
create function kazsocial_guard_profile_install()
    returns trigger
    language plpgsql
    as $$
declare
    ctx text;
begin
    begin
        raise exception 'kazsocial-stack';
    exception when others then
        get stacked diagnostics ctx = pg_exception_context;
    end;
    if ctx not like '%function kazsocial_apply_profile(%' then
        raise exception 'a profile install is written only by applying a profile. لا يكتب تثبيت الملف إلا بتطبيق ملف.';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;

create trigger profile_installs_guard before insert or delete on profile_installs
    for each row execute function kazsocial_guard_profile_install();
