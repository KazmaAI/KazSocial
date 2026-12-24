-- 0012_card_destination: the chat a card was sent to, stored before it leaves.
--
-- A card that left while its message row could not be written is recorded
-- later from the journal. The member's direct chat may have changed by then,
-- so the destination is kept with the card. Cards of before this have none,
-- and take the link's chat.

alter table channel_approval_cards add column sent_chat_id text;
