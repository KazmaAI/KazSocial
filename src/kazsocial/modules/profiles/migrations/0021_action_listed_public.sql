-- 0021_action_listed_public: whether an action is listed as public, asked of
-- the module that owns the list.
--
-- For an upgrade, which runs while the rules of this version may not be
-- installed yet, so it does not require them. It permits nothing: an action
-- that is not listed is treated as private by whoever asks.

create function kazsocial_action_listed_public(p_action text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from public_actions
        where action_id = p_action and visibility = 'public')
$$;
