-- 0037_early_opt_out: a public request to stop that arrives before the
-- publication it answers has its id.
--
-- Kept as an early delivery report is, for 30 days, with no word of what was
-- said: who asked, the id they answered, and the publications that were then
-- on their way. While one of those has no id and no outcome, nothing is sent
-- to the person. The publication that takes the id applies the request in the
-- same transaction.

create table conv_opt_out_reports (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    external_user_id text not null,
    candidates uuid[] not null default '{}',
    reported_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, account_id, external_id, external_user_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index conv_opt_out_reports_tenant_idx on conv_opt_out_reports (tenant_id, created_at);
create index conv_opt_out_reports_person_idx
    on conv_opt_out_reports (tenant_id, account_id, external_user_id);
create trigger conv_opt_out_reports_touch before update on conv_opt_out_reports
    for each row execute function kazsocial_touch_updated_at();
alter table conv_opt_out_reports enable row level security;
alter table conv_opt_out_reports force row level security;
create policy conv_opt_out_reports_tenant on conv_opt_out_reports using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create function kazsocial_apply_early_opt_out()
    returns trigger
    language plpgsql
    as $$
declare
    asked record;
begin
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
    for asked in
        delete from conv_opt_out_reports
            where tenant_id = NEW.tenant_id and account_id = NEW.account_id
              and external_id = NEW.external_id
            returning external_user_id, reported_at
    loop
        continue when asked.reported_at < now() - interval '30 days';
        insert into conv_people (id, tenant_id, account_id, network, external_user_id,
                                 handle, display_name, tags, first_seen, last_seen)
            select gen_random_uuid(), NEW.tenant_id, NEW.account_id, a.network,
                   asked.external_user_id, '', '', array['never_reply'],
                   asked.reported_at, asked.reported_at
            from conv_accounts a
            where a.tenant_id = NEW.tenant_id and a.id = NEW.account_id
            on conflict (tenant_id, account_id, external_user_id) do update
                set tags = array_append(conv_people.tags, 'never_reply')
                where not ('never_reply' = any (conv_people.tags));
    end loop;
    return NEW;
end;
$$;

create trigger conv_publications_early_opt_out
    after insert or update of external_id on conv_publications
    for each row when (NEW.external_id is not null)
    execute function kazsocial_apply_early_opt_out();
