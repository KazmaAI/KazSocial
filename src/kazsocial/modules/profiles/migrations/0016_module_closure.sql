-- 0016_module_closure: a module is on only when every module it requires is on.
-- The check runs at the end of the transaction, after the profile lock has
-- been taken and after every row of this change is written. A direct choice,
-- an addition, a removal and an apply all meet it. Enabling one module while
-- a second connection has turned its dependency off is refused.

create function kazsocial_guard_enabled_closure()
    returns trigger
    language plpgsql
    as $$
declare
    live boolean;
    missing text;
begin
    select enabled into live from profile_modules where id = new.id;
    if not coalesce(live, false) then
        return null;
    end if;
    with recursive needed as (
        select profile_module_requires.requires_id as module_id
        from profile_module_requires
        where profile_module_requires.module_id = new.module_id
        union
        select edge.requires_id
        from profile_module_requires as edge
        join needed on needed.module_id = edge.module_id
    )
    select needed.module_id into missing
    from needed
    where not exists (
        select 1 from profile_modules as dep
        where dep.tenant_id = new.tenant_id
          and dep.module_id = needed.module_id
          and dep.enabled
    )
    limit 1;
    if missing is not null then
        raise exception '%', format(
            'a module cannot be turned on while a module it requires is off (%s requires %s). لا يمكن تشغيل الوحدة بينما وحدة تحتاج إليها متوقفة (%s تحتاج %s).',
            new.module_id, missing, new.module_id, missing);
    end if;
    return null;
end;
$$;

create constraint trigger kazsocial_module_closure
    after insert or update on profile_modules
    deferrable initially deferred
    for each row
    execute function kazsocial_guard_enabled_closure();
