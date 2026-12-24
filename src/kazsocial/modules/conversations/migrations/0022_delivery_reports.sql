-- 0022_delivery_reports: what a platform says about our own post after it
-- accepted it.
--
-- It could not deliver it, or it deleted it. Both find the publication by the
-- account and the platform's id. A report may come before the publication has
-- that id, so it is kept, and the publication takes it when the id is written.
-- A report for an id we never published waits and changes nothing. The effect
-- journal is not touched: the platform did accept the send.

create table conv_delivery_reports (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    -- The platform's words. Emptied once the publication holds them.
    reason text not null default '' check (length(reason) <= 500),
    reported_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, account_id, external_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index conv_delivery_reports_tenant_idx on conv_delivery_reports (tenant_id, created_at);
create trigger conv_delivery_reports_touch before update on conv_delivery_reports
    for each row execute function kazsocial_touch_updated_at();
alter table conv_delivery_reports enable row level security;
alter table conv_delivery_reports force row level security;
create policy conv_delivery_reports_tenant on conv_delivery_reports using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

alter table conv_publications add column delivery_failed_at timestamptz;

-- One writer at a time for one platform id, until this transaction ends. The
-- same key as the intake holds, so a report and the publication that gets the
-- id cannot each miss the other.
create function kazsocial_hold_external(p_tenant uuid, p_account uuid, p_external text)
    returns void
    language sql
    as $$
    select pg_advisory_xact_lock(hashtextextended(
        'kazsocial-intake:' || p_tenant || ':' || p_account || ':' || p_external, 0));
$$;

-- The reason as a publication may hold it: nothing for a draft whose source
-- was erased.
create function kazsocial_delivery_reason(p_tenant uuid, p_draft uuid, p_reason text)
    returns text
    language sql
    stable
    as $$
    select case when exists (
        select 1 from conv_drafts
            where tenant_id = p_tenant and id = p_draft and source_erased_at is not null
    ) then '' else p_reason end;
$$;

create function kazsocial_publication_reports()
    returns trigger
    language plpgsql
    as $$
declare
    told text;
begin
    if TG_OP = 'UPDATE' then
        -- A deleted post stays deleted, and a failed delivery stays failed,
        -- whatever a later answer about the send says.
        if OLD.state = 'deleted' then
            NEW.state := 'deleted';
        end if;
        if OLD.delivery_failed_at is not null then
            NEW.delivery_failed_at := OLD.delivery_failed_at;
            if NEW.state not in ('failed', 'deleted') then
                NEW.state := 'failed';
                NEW.detail := OLD.detail;
                NEW.published_at := OLD.published_at;
            end if;
            return NEW;
        end if;
        if NEW.external_id is not distinct from OLD.external_id then
            return NEW;
        end if;
    end if;
    if NEW.external_id is null or NEW.state = 'deleted' then
        return NEW;
    end if;
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
    if exists (
        select 1 from conv_network_deletions
            where tenant_id = NEW.tenant_id and account_id = NEW.account_id
              and external_id = NEW.external_id and subject = 'content' and kind = 'deleted'
    ) then
        NEW.state := 'deleted';
        return NEW;
    end if;
    select reason into told from conv_delivery_reports
        where tenant_id = NEW.tenant_id and account_id = NEW.account_id
          and external_id = NEW.external_id;
    if found then
        NEW.state := 'failed';
        NEW.delivery_failed_at := now();
        NEW.detail := kazsocial_delivery_reason(NEW.tenant_id, NEW.draft_id, told);
        update conv_delivery_reports set reason = ''
            where tenant_id = NEW.tenant_id and account_id = NEW.account_id
              and external_id = NEW.external_id;
    end if;
    return NEW;
end;
$$;

create trigger conv_publications_reports
    before insert or update on conv_publications
    for each row execute function kazsocial_publication_reports();

create function kazsocial_apply_delivery_report()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
    update conv_publications
        set state = 'failed', delivery_failed_at = now(),
            detail = kazsocial_delivery_reason(tenant_id, draft_id, NEW.reason)
        where tenant_id = NEW.tenant_id and account_id = NEW.account_id
          and external_id = NEW.external_id and delivery_failed_at is null
          and state in ('pending', 'published', 'outcome_unknown');
    if found then
        update conv_delivery_reports set reason = ''
            where tenant_id = NEW.tenant_id and id = NEW.id;
    end if;
    return NEW;
end;
$$;

create trigger conv_delivery_reports_apply
    after insert on conv_delivery_reports
    for each row execute function kazsocial_apply_delivery_report();

create function kazsocial_publication_deleted()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_publications set state = 'deleted'
        where tenant_id = NEW.tenant_id and account_id = NEW.account_id
          and external_id = NEW.external_id and state <> 'deleted';
    return NEW;
end;
$$;

create trigger conv_network_deletions_publications
    after insert or update of kind on conv_network_deletions
    for each row when (NEW.subject = 'content' and NEW.kind = 'deleted')
    execute function kazsocial_publication_deleted();
