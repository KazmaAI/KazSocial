-- 0032_report_expiry: a delivery report waits 30 days for its publication and
-- no longer, whether or not another report ever arrives.

create or replace function kazsocial_publication_reports()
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
          and external_id = NEW.external_id
          and reported_at >= now() - interval '30 days';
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

