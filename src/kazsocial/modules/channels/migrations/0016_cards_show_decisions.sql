-- 0016_cards_show_decisions: a card whose request was decided or changed
-- somewhere else is replaced once, and this says it was.
alter table channel_approval_cards add column closed_shown_at timestamptz;
