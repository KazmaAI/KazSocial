-- 0017_reply_tokens: a platform's short-lived token for answering one message.
--
-- Sealed by the vault, taken once, and emptied when taken, expired, or when its
-- message or person goes. The row stays so a send can tell "expired" or "used"
-- from "there was none".

create table conv_reply_tokens (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    interaction_id uuid not null,
    state text not null check (state in ('held', 'used', 'expired', 'erased')),
    sealed bytea,
    expires_at timestamptz not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check ((state = 'held') = (sealed is not null)),
    unique (tenant_id, interaction_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, interaction_id)
        references conv_interactions (tenant_id, id) on delete cascade
);
create index conv_reply_tokens_tenant_idx on conv_reply_tokens (tenant_id, created_at);
create index conv_reply_tokens_due_idx on conv_reply_tokens (tenant_id, expires_at)
    where state = 'held';
create trigger conv_reply_tokens_touch before update on conv_reply_tokens
    for each row execute function kazsocial_touch_updated_at();
alter table conv_reply_tokens enable row level security;
alter table conv_reply_tokens force row level security;
create policy conv_reply_tokens_tenant on conv_reply_tokens using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Deleted on its network, or anything else that ends what was made from it.
create function kazsocial_erase_reply_token()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_reply_tokens set state = 'erased', sealed = null
        where tenant_id = NEW.tenant_id and interaction_id = NEW.id and state = 'held';
    return NEW;
end;
$$;

create trigger conv_interactions_erase_reply_token
    after update on conv_interactions
    for each row
    when ((OLD.deleted_on_network_at is null and NEW.deleted_on_network_at is not null)
          or (OLD.source_erased_at is null and NEW.source_erased_at is not null))
    execute function kazsocial_erase_reply_token();
