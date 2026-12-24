-- 0020_bound_choices: the profile functions the database's owner calls bind
-- the organisation they are given, so the owner need not be a superuser.
--
-- The three writers are long and are changed by later migrations, so each is
-- rewritten from its own stored definition with one line added in front of its
-- first check. A definition without that check stops the migration.

create or replace function kazsocial_tenant_option_choices_json(p_tenant uuid)
    returns jsonb
    language plpgsql
    stable
    as $$
begin
    perform kazsocial_bind_organisation(p_tenant);
    return (
        select coalesce(
            jsonb_agg(jsonb_build_object(
                'option_id', option_id,
                'enabled', enabled,
                'off_cause', off_cause,
                'removed_with', removed_with
            ) order by option_id),
            '[]'::jsonb)
        from profile_options
        where tenant_id = p_tenant);
end;
$$;

do $do$
declare
    target record;
    found integer := 0;
    check_line constant text := 'perform kazsocial_require_rules();';
begin
    for target in
        select pg_get_functiondef(p.oid) as definition, p.proname as name
        from pg_proc p
        where p.proname in ('kazsocial_apply_profile', 'kazsocial_add_module', 'kazsocial_remove_module')
          and p.pronamespace = current_schema()::regnamespace
    loop
        if position(check_line in target.definition) = 0 then
            raise exception 'the function % has no rules check. الدالة بلا فحص للقواعد.', target.name;
        end if;
        execute replace(
            target.definition, check_line,
            'perform kazsocial_bind_organisation(p_tenant); ' || check_line);
        found := found + 1;
    end loop;
    if found <> 3 then
        raise exception 'expected three profile functions. المتوقع ثلاث دوال للملفات.';
    end if;
end;
$do$;
