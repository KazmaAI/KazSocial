-- 0029_send_bindings: what a send is bound to, answered by this module.
--
-- The workspace of a connected account is the stored one. A caller's context
-- may name another, or none, and a stop switch of the workspace must still be
-- found.

create function kazsocial_account_workspace(p_tenant uuid, p_account uuid)
    returns uuid
    language sql
    stable
    as $$
    select workspace_id from conv_accounts
    where tenant_id = p_tenant and id = p_account;
$$;

-- A template row with wording is one revision. A send and its approval name
-- the row, so its name, language and wording never change: a platform sync
-- that records others retires the row and adds one. A retired revision is not
-- approved for anything.

alter table conv_message_templates add column retired_at timestamptz;

alter table conv_message_templates
    drop constraint conv_message_templates_tenant_id_account_id_external_id_key;
create unique index conv_message_templates_live
    on conv_message_templates (tenant_id, account_id, external_id)
    where retired_at is null;

create function kazsocial_guard_template_revision()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.account_id is distinct from OLD.account_id
       or NEW.network is distinct from OLD.network
       or NEW.external_id is distinct from OLD.external_id
       or (OLD.body <> '' and (NEW.name, NEW.language, NEW.body)
           is distinct from (OLD.name, OLD.language, OLD.body))
       or (OLD.retired_at is not null and NEW.retired_at is null) then
        raise exception 'a template revision keeps what it recorded';
    end if;
    return NEW;
end;
$$;

create trigger conv_message_templates_revision
    before update on conv_message_templates
    for each row execute function kazsocial_guard_template_revision();

create or replace function kazsocial_template_send_allowed(
    p_tenant uuid, p_account uuid, p_template uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_message_templates
        where tenant_id = p_tenant
          and id = p_template
          and account_id = p_account
          and status = 'approved'
          and retired_at is null);
$$;

create or replace function kazsocial_template_send_allowed(
    p_tenant uuid, p_account uuid, p_template uuid, p_text text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_message_templates
        where tenant_id = p_tenant
          and id = p_template
          and account_id = p_account
          and status = 'approved'
          and retired_at is null
          and body <> ''
          and body = p_text);
$$;

-- The revision of the words one draft version was written from.
create function kazsocial_draft_source_revision(p_tenant uuid, p_draft uuid, p_version integer)
    returns integer
    language sql
    stable
    as $$
    select coalesce(source_revision, 0) from conv_draft_versions
    where tenant_id = p_tenant and draft_id = p_draft and number = p_version;
$$;
