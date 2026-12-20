-- 0004_send_worker: a waiting run names its request, its policy and its cards.
--
-- The send path used to rebuild the record with no flow, so the approval step
-- could be satisfied by an approved request under any policy. The waiting run
-- now stores the exact request it waits for and the policy that request was
-- opened under, and the worker that drains completions also drains the cards
-- that were not sent yet (cards_sent_at is null).

alter table flow_runs
    add column approval_request_id uuid,
    add column approval_policy_id uuid,
    add column cards_sent_at timestamptz,
    add foreign key (tenant_id, approval_request_id)
        references approval_requests (tenant_id, id) on delete set null (approval_request_id),
    add foreign key (tenant_id, approval_policy_id)
        references approval_policies (tenant_id, id) on delete set null (approval_policy_id);

create index flow_runs_card_work_idx on flow_runs (tenant_id, created_at)
    where status = 'waiting_for_approval' and cards_sent_at is null;
