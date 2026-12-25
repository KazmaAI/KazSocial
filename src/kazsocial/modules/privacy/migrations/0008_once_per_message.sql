-- 0008_once_per_message: a message that is handled again records nothing twice.

-- An answer keeps its message in the evidence: "question:<draft>;answer:<message>".
create unique index consent_records_answer_once
    on consent_records (tenant_id, split_part(evidence_ref, ';answer:', 2), purpose)
    where method in ('private_message', 'chat') and evidence_ref like '%;answer:%';

-- The message a request about a person came in. One message, one request.
alter table data_subject_requests add column source_ref uuid;
create unique index data_subject_requests_source_once
    on data_subject_requests (tenant_id, source_ref) where source_ref is not null;
