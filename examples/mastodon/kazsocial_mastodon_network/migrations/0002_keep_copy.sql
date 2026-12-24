-- The notes' triggers, from the conversations module's one function. It clears
-- body when the message is deleted or its author erased, and refuses text
-- that arrives after that. What 0001 wrote by hand is taken away. Writing them
-- by hand stays allowed.

drop trigger mastodon_network_deletions on conv_network_deletions;
drop trigger mastodon_notes_no_tombstone_text on mastodon_notes;
drop function kazsocial_mastodon_on_network_deletion();
drop function kazsocial_mastodon_refuse_tombstone_text();
drop function kazsocial_mastodon_content_lock(uuid, uuid, text, text);

select kazsocial_keep_copy('mastodon_notes', array['body']);
