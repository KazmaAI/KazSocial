-- 0004_hold_record: a legal hold is a record. It is released, never deleted,
-- and it never comes to cover less than it did.
--
-- A deleted row would let the removal that the hold refuses go through. So a
-- row is never deleted or truncated. A release says who, when and why, once. A
-- released hold is not reopened: a new hold is placed. What a hold covers may
-- grow and never shrink: a data class is never dropped, a named subject is
-- never changed or removed, and a hold on everything (no class, no subject)
-- stays a hold on everything.

create function kazsocial_legal_hold_guard()
    returns trigger
    language plpgsql
    as $$
declare
    v_member_gone boolean;
begin
    if tg_op in ('DELETE', 'TRUNCATE') then
        raise exception 'A legal hold is released, never deleted. يُرفع التحفّظ القانوني ولا يُحذف.'
            using errcode = 'check_violation';
    end if;

    if new.released_at is null then
        if new.released_by is not null or new.release_reason is not null then
            raise exception 'A release says when. يجب أن يذكر الرفع وقته.'
                using errcode = 'check_violation';
        end if;
    elsif tg_op = 'INSERT' or old.released_at is null then
        if new.released_by is null or btrim(coalesce(new.release_reason, '')) = '' then
            raise exception 'A release says who and why. يجب أن يذكر الرفع من رفعه ولماذا.'
                using errcode = 'check_violation';
        end if;
    end if;
    if tg_op = 'INSERT' then
        return new;
    end if;

    if new.id <> old.id or new.tenant_id <> old.tenant_id then
        raise exception 'A legal hold keeps its identity. لا تتغير هوية التحفّظ.'
            using errcode = 'check_violation';
    end if;
    if old.released_at is not null then
        -- Removing the member who released it clears the name, and only that.
        v_member_gone := new.released_by is null and old.released_by is not null
            and not kazsocial_member_exists(old.tenant_id, old.released_by);
        if new.released_at is distinct from old.released_at
           or new.release_reason is distinct from old.release_reason
           or (new.released_by is distinct from old.released_by and not v_member_gone) then
            raise exception 'A release is not changed or undone. لا يُغيَّر رفع التحفّظ ولا يُلغى.'
                using errcode = 'check_violation';
        end if;
    end if;

    if (cardinality(old.data_classes) = 0 and old.subject_kind is null
            and old.subject_key_hash is null
            and (cardinality(new.data_classes) > 0 or new.subject_kind is not null
                 or new.subject_key_hash is not null))
       or not new.data_classes @> old.data_classes
       or ((old.subject_kind is not null or old.subject_key_hash is not null)
           and (new.subject_kind is distinct from old.subject_kind
                or new.subject_key_hash is distinct from old.subject_key_hash)) then
        raise exception 'A legal hold never comes to cover less. لا يضيق نطاق التحفّظ القانوني أبدا.'
            using errcode = 'check_violation';
    end if;
    return new;
end;
$$;

create trigger legal_holds_record before insert or update or delete on legal_holds
    for each row execute function kazsocial_legal_hold_guard();
create trigger legal_holds_no_truncate before truncate on legal_holds
    for each statement execute function kazsocial_legal_hold_guard();
