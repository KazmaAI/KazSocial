-- 0023_opt_out_words: the words an organisation adds to the opt-out words.
--
-- The built-in words are in the code and no row removes them. These are the
-- organisation's own wording, not a person's.

create table conv_opt_out_words (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    word text not null check (length(word) between 1 and 100),
    -- The word as it is compared, so one word is stored once.
    folded text not null check (folded <> ''),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, folded)
);
create index conv_opt_out_words_tenant_idx on conv_opt_out_words (tenant_id, created_at);
create trigger conv_opt_out_words_touch before update on conv_opt_out_words
    for each row execute function kazsocial_touch_updated_at();
alter table conv_opt_out_words enable row level security;
alter table conv_opt_out_words force row level security;
create policy conv_opt_out_words_tenant on conv_opt_out_words using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
