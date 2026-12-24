-- 0027_account_of_interaction: which account a stored interaction belongs to.
--
-- The flows module asks this to run the approvals of different accounts at once
-- and one account's in order. It takes the id as an event carries it, as text,
-- and answers null for anything that is no stored interaction of the tenant.

create function kazsocial_account_of_interaction(p_tenant uuid, p_interaction text)
    returns uuid
    language sql
    stable
    as $$
    select account_id from conv_interactions
    where tenant_id = p_tenant
      and id = case
          when p_interaction ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
          then p_interaction::uuid
      end;
$$;
