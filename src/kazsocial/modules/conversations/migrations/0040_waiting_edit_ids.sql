-- 0040_waiting_edit_ids: the id of an edit whose message is not stored yet.
--
-- Its author is not known until the message comes, so the row waits with the id
-- of the person who reported the edit and stands for nothing. When the message
-- comes, a row of its own author stands for it (the reporter is emptied) and
-- the others go. One that waits 30 days goes too. Ids only.

alter table conv_edit_ids add column external_user_id text not null default '';
alter table conv_edit_ids
    drop constraint conv_edit_ids_tenant_id_account_id_edit_external_id_externa_key;
alter table conv_edit_ids add constraint conv_edit_ids_one
    unique (tenant_id, account_id, edit_external_id, external_id, external_user_id);
create index conv_edit_ids_message_idx on conv_edit_ids (tenant_id, account_id, external_id);
