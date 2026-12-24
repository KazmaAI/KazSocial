-- 0003_private_kinds: emptying the private-kind list would let a private kind
-- be stored as public. TRUNCATE skips a row trigger, so it is refused too.
-- A new kind may still be inserted. A kind may not be removed or renamed.

create function kazsocial_guard_private_kind()
    returns trigger
    language plpgsql
    as $$
begin
    if tg_op = 'INSERT' then
        return new;
    end if;
    if tg_op = 'UPDATE' and new.kind is not distinct from old.kind then
        return new;
    end if;
    raise exception 'a private kind cannot be removed. لا يحذف نوع خاص.';
end;
$$;

create trigger conv_private_kinds_guard
    before insert or update or delete on conv_private_kinds
    for each row execute function kazsocial_guard_private_kind();

create trigger conv_private_kinds_truncate before truncate on conv_private_kinds
    for each statement execute function kazsocial_guard_rule_truncate();
