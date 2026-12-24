-- 0048_withdrawn_before_stored: an edit that came before its message.
--
-- The table that keeps an edit's id until its message is stored also keeps when
-- such an edit was made, and by whom. No word. The message, or an older edit of
-- it, that comes later is stored without its words and gets no work. A row
-- expires as the others of its kind do.

alter table conv_edit_ids add column edited_at timestamptz;

create function kazsocial_withdrawn_before_stored()
    returns trigger
    language plpgsql
    as $$
declare
    v_at timestamptz;
begin
    select max(e.edited_at) into v_at from conv_edit_ids e
        join conv_people p on p.tenant_id = e.tenant_id and p.id = NEW.person_id
        where e.tenant_id = NEW.tenant_id and e.account_id = NEW.account_id
          and e.external_id = NEW.external_id
          and e.external_user_id = p.external_user_id
          and e.created_at >= now() - interval '30 days';
    if v_at is not null and (NEW.edited_at is null or NEW.edited_at < v_at) then
        NEW.text := '';
        NEW.text_digest := null;
        NEW.text_expires_at := null;
        NEW.edited_at := v_at;
    end if;
    return NEW;
end;
$$;

-- By its name, after the other checks of an arriving message.
create trigger conv_interactions_zz_withdrawn
    before insert on conv_interactions
    for each row execute function kazsocial_withdrawn_before_stored();

create function kazsocial_no_work_for_withdrawn()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.status = 'pending' and exists (
        select 1 from conv_interactions i
        join conv_edit_ids e on e.tenant_id = i.tenant_id and e.account_id = i.account_id
            and e.external_id = i.external_id and e.edited_at = i.edited_at
        where i.tenant_id = NEW.tenant_id and i.id = NEW.interaction_id and i.text = ''
    ) then
        NEW.status := 'cancelled';
        NEW.last_error := 'the message was edited before it arrived';
    end if;
    return NEW;
end;
$$;

create trigger conv_intake_work_withdrawn
    before insert or update of status on conv_intake_work
    for each row execute function kazsocial_no_work_for_withdrawn();
