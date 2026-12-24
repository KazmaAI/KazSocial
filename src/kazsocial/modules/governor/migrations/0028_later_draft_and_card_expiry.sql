-- 0028_later_draft_and_card_expiry: the send of a later draft, and a request's end.
--
-- A draft written after another draft's send never left has a journal key that
-- names it: action:interaction:draft:version[:e<revision>]. The plain key of
-- 0025 stays for the first. A send under either is this request's only when its
-- publication is of the request's draft.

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
        cross join lateral (
            values (''), (':' || r.draft_id::text)
        ) d (draft)
        cross join lateral kazsocial_effect_delivery(
            r.tenant_id,
            r.action || ':' || r.subject_id::text || d.draft || ':' || r.draft_version::text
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

-- When a request ends, for the staff card that asks about it.
create function kazsocial_approval_expires_at(p_tenant uuid, p_request uuid)
    returns timestamptz
    language sql
    stable
    as $$
    select expires_at from approval_requests where tenant_id = p_tenant and id = p_request
$$;
