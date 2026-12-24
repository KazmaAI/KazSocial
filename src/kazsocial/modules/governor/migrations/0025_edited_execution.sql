-- 0025_edited_execution: a reply to edited words is recorded as sent.
--
-- The journal key of an answer to an edited message ends in :e<revision>. 0014
-- looked the send up without it, found nothing, and the approval stayed
-- unsent: the write was refused and the worker's pass never recorded it.

create or replace function kazsocial_approval_effect_done(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from approval_requests r
        cross join lateral (
            select kazsocial_draft_source_revision(r.tenant_id, r.draft_id, r.draft_version)
                as revision
        ) v
        cross join lateral kazsocial_effect_delivery(
            r.tenant_id,
            r.action || ':' || r.subject_id::text || ':' || r.draft_version::text
                || case when v.revision > 0 then ':e' || v.revision::text else '' end
        ) e
        where r.tenant_id = p_tenant
          and r.id = p_request
          and r.draft_id is not null
          and r.draft_version is not null
          and r.subject_digest <> ''
          and e.kind = r.action
          and e.target = r.account_id::text
          and e.request_digest = r.subject_digest
          and e.status in ('done', 'reconciled_done')
          and kazsocial_publication_draft(r.tenant_id, e.id) = r.draft_id
    );
$$;
