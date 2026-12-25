-- 0058_consent_asked: which message was answered with the consent question.
--
-- The reply's words are erased once it is sent, so the words cannot be searched
-- later. The message they answered is marked instead.

alter table conv_interactions add column consent_asked_at timestamptz;
