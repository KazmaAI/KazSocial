-- 0031_floor_titles: no floor's own words are kept, about any message.
--
-- The code stores a floor's declared title, so the triggers of 0030 have
-- nothing to clear.

drop trigger conv_interactions_floor_words on conv_interactions;
drop trigger conv_interactions_floor_words_gone on conv_interactions;
drop function kazsocial_clear_floor_words();
