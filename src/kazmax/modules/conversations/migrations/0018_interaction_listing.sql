-- 0018_interaction_listing: an account's interactions are listed newest first.

create index conv_interactions_account_newest_idx
    on conv_interactions (tenant_id, account_id, occurred_at desc, id desc);
