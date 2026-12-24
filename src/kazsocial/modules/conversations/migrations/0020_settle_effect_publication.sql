-- 0020_settle_effect_publication: an answer about an effect settles one publication.
--
-- A later attempt under an effect starts only when the earlier one provably did
-- nothing. So only the last attempt takes the answer and the id, and an earlier
-- unsettled one is failed. An id another publication of the account holds
-- stays with it. A deleted publication stays deleted.

create function kazsocial_settle_effect_publication(
    p_tenant uuid, p_effect uuid, p_account uuid, p_state text, p_external text, p_detail text
) returns void
language plpgsql
as $$
declare
    v_target uuid;
    v_external text := p_external;
begin
    select id into v_target from conv_publications
        where tenant_id = p_tenant and effect_id = p_effect and account_id = p_account
          and state <> 'deleted'
        order by created_at desc, id desc
        limit 1
        for update;
    if v_target is null then
        return;
    end if;
    update conv_publications
        set state = 'failed'
        where tenant_id = p_tenant and effect_id = p_effect and account_id = p_account
          and id <> v_target and state in ('pending', 'outcome_unknown');
    if exists (
        select 1 from conv_publications
            where tenant_id = p_tenant and account_id = p_account
              and external_id = p_external and id <> v_target
    ) then
        v_external := null;
    end if;
    update conv_publications
        set state = p_state,
            external_id = coalesce(v_external, external_id),
            detail = p_detail,
            published_at = case
                when p_state = 'published' then coalesce(published_at, now())
                else published_at
            end
        where tenant_id = p_tenant and id = v_target
          and (p_state = 'published' or state in ('pending', 'outcome_unknown'));
end;
$$;
