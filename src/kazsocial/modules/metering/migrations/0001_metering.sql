-- 0001_metering: moved from the legacy 0020_observability_metering (docs/08-modules.md).

-- Plans and their limits.
create table plans (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    code text not null,
    name_en text not null,
    name_ar text not null,
    limits jsonb not null default '[]',
    price_minor bigint not null default 0,
    currency text not null default 'USD',
    period text not null default 'month' check (period in ('day', 'month', 'year', 'total')),
    features text[] not null default '{}',
    public boolean not null default true,
    active boolean not null default true,
    provider_price_ref text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, code),
    unique (tenant_id, id)
);
create index plans_tenant_idx on plans (tenant_id, created_at);
create trigger plans_touch before update on plans
    for each row execute function kazsocial_touch_updated_at();
alter table plans enable row level security;
alter table plans force row level security;
create policy plans_tenant on plans using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The plan each organisation is on, with its limits.
create table tenant_plans (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    plan_code text not null,
    limits jsonb not null default '[]',
    price_minor bigint not null default 0,
    currency text not null default 'USD',
    period text not null default 'month' check (period in ('month', 'year')),
    status text not null default 'active' check (status in ('trial', 'active', 'past_due', 'cancelled', 'ended')),
    starts_at timestamptz not null,
    ends_at timestamptz,
    trial_ends_at timestamptz,
    billing_provider text,
    provider_customer_ref text,
    provider_subscription_ref text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id)
);
create index tenant_plans_tenant_idx on tenant_plans (tenant_id, created_at);
create index tenant_plans_status_idx on tenant_plans (tenant_id, status);
create unique index tenant_plans_current_idx on tenant_plans (tenant_id) where status in ('trial', 'active', 'past_due');
create trigger tenant_plans_touch before update on tenant_plans
    for each row execute function kazsocial_touch_updated_at();
alter table tenant_plans enable row level security;
alter table tenant_plans force row level security;
create policy tenant_plans_tenant on tenant_plans using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Usage per metric and period, with reservations.
create table usage_counters (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    metric text not null,
    period text not null check (period in ('day', 'month', 'year', 'total')),
    period_start timestamptz not null,
    workspace_id uuid,
    used bigint not null default 0,
    reserved bigint not null default 0,
    hard_limit bigint,
    soft_limit bigint,
    near_limit_notified_at timestamptz,
    exhausted_notified_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index usage_counters_tenant_idx on usage_counters (tenant_id, created_at);
create unique index usage_counters_period_idx on usage_counters (tenant_id, metric, period, period_start, coalesce(workspace_id, '00000000-0000-0000-0000-000000000000'::uuid));
create trigger usage_counters_touch before update on usage_counters
    for each row execute function kazsocial_touch_updated_at();
alter table usage_counters enable row level security;
alter table usage_counters force row level security;
create policy usage_counters_tenant on usage_counters using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Every counted use.
create table usage_events (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    metric text not null check (metric in ('posts', 'replies', 'direct_messages', 'network_reads', 'model_input_tokens', 'model_output_tokens', 'model_cost_micros', 'embedding_tokens', 'storage_bytes', 'api_calls', 'webhook_deliveries', 'members', 'workspaces', 'connected_accounts', 'kb_documents', 'audience_people')),
    quantity bigint not null,
    occurred_at timestamptz not null default now(),
    workspace_id uuid,
    source text not null,
    ref text,
    idempotency_key text,
    reservation_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index usage_events_tenant_idx on usage_events (tenant_id, created_at);
create index usage_events_metric_occurred_at_idx on usage_events (tenant_id, metric, occurred_at);
create unique index usage_events_idempotency_idx on usage_events (tenant_id, idempotency_key) where idempotency_key is not null;
create trigger usage_events_touch before update on usage_events
    for each row execute function kazsocial_touch_updated_at();
alter table usage_events enable row level security;
alter table usage_events force row level security;
create policy usage_events_tenant on usage_events using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Invoices, with lines and the provider's reference.
create table invoices (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    number text not null,
    status text not null default 'draft' check (status in ('draft', 'issued', 'paid', 'void', 'overdue')),
    period_start timestamptz not null,
    period_end timestamptz not null,
    currency text not null,
    subtotal_minor bigint not null default 0,
    tax_minor bigint not null default 0,
    total_minor bigint not null default 0,
    lines jsonb not null default '[]',
    buyer_details jsonb not null default '{}',
    provider text,
    provider_ref text,
    e_invoice_ref text,
    issued_at timestamptz,
    due_at timestamptz,
    paid_at timestamptz,
    media_object_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, number),
    unique (tenant_id, id),
    foreign key (tenant_id, media_object_id) references media_objects (tenant_id, id) on delete set null (media_object_id)
);
create index invoices_tenant_idx on invoices (tenant_id, created_at);
create index invoices_status_due_at_idx on invoices (tenant_id, status, due_at);
create trigger invoices_touch before update on invoices
    for each row execute function kazsocial_touch_updated_at();
alter table invoices enable row level security;
alter table invoices force row level security;
create policy invoices_tenant on invoices using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
