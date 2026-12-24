-- 0007_one_pending_request: one open request for one binding.
--
-- Two openers can both see no pending row and both insert. The index is the
-- claim. The second insert does nothing, and the caller reads the stored row.
-- A null account is not a binding the opener writes, so it is not collapsed.

create unique index approval_requests_one_pending_idx
    on approval_requests (tenant_id, draft_id, draft_version, subject_id, account_id, action)
    where status = 'pending' and executed_at is null;
