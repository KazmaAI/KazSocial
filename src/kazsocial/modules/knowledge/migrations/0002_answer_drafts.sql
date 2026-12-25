-- 0002_answer_drafts: a draft answer has no approver yet; an approved one must name who and when.

alter table approved_answers alter column approved_by drop not null;
alter table approved_answers alter column approved_at drop not null;
alter table approved_answers add constraint approved_answers_signed_check
    check (state <> 'approved' or (approved_by is not null and approved_at is not null));
