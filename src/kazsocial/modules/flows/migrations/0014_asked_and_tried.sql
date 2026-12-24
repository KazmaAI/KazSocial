-- 0014_asked_and_tried: who asked for a waiting reply, and whether it was tried.
--
-- The worker resumes an approved reply as the system. asked_by is the member
-- who asked for it, so that a closed circuit still knows them then. An
-- automatic reply names nobody. send_tried_at is when the approved send was
-- first tried: a later try has waited, and an approval that ran out meanwhile
-- does not send.

alter table flow_runs
    add column asked_by uuid,
    add column send_tried_at timestamptz,
    add foreign key (tenant_id, asked_by)
        references members (tenant_id, id) on delete set null (asked_by);
