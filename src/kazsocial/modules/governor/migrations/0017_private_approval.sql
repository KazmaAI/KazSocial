-- 0017_private_approval: a private action gets the rule a public one has.
--
-- A policy that needs no person cannot auto-approve a private action unless the
-- organisation said governor.private_approval is none. A setting that is not
-- there is not that answer. Every other rule of the guard from 0014 is kept.

create or replace function kazsocial_guard_approval_request()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'INSERT' then
        if NEW.status = 'approved' then
            raise exception 'a request is approved only by its decisions';
        end if;
        if NEW.approvals_count <> 0 then
            raise exception 'approvals are counted from decisions';
        end if;
        if NEW.executed_at is not null then
            raise exception
                'an execution is recorded only for an approved request that still permits';
        end if;
        if NEW.claimed_at is not null then
            raise exception
                'a claim is recorded only for an approved request that still permits';
        end if;
        if NEW.required_approvals = 0 and not exists (
            select 1 from approval_policies p
            where p.tenant_id = NEW.tenant_id
              and p.id = NEW.policy_id
              and p.active
              and p.required_approvals = 0
        ) then
            raise exception
                'a policy auto-approval needs an active policy that requires no person';
        end if;
        if NEW.required_approvals = 0
           and not (
               (NEW.draft_id is not null
                and NEW.draft_version is not null
                and NEW.draft_version = kazsocial_draft_version(NEW.tenant_id, NEW.draft_id))
               or (NEW.draft_id is null and NEW.subject_digest <> '')
           ) then
            raise exception 'a policy auto-approval needs the live text';
        end if;
        if NEW.required_approvals = 0
           and kazsocial_tenant_setting_text(NEW.tenant_id, 'governor.public_approval') = 'required'
           and exists (
               select 1 from approval_policies p
               where p.tenant_id = NEW.tenant_id
                 and p.id = NEW.policy_id
                 and kazsocial_action_is_public(p.action)
           ) then
            raise exception 'a public action needs a person to approve it';
        end if;
        if NEW.required_approvals = 0
           and exists (
               select 1 from approval_policies p
               where p.tenant_id = NEW.tenant_id
                 and p.id = NEW.policy_id
                 and kazsocial_action_visibility(p.action) = 'private'
           )
           and kazsocial_tenant_setting_text(NEW.tenant_id, 'governor.private_approval')
               is distinct from 'none' then
            raise exception 'a private action needs a person to approve it';
        end if;
        return NEW;
    end if;
    if NEW.required_approvals is distinct from OLD.required_approvals then
        raise exception 'the required approvals do not change';
    end if;
    if pg_trigger_depth() = 1
       and NEW.status = 'approved'
       and OLD.status is distinct from 'approved' then
        raise exception 'a request is approved only by its decisions';
    end if;
    if pg_trigger_depth() > 1
       and NEW.status = 'approved'
       and OLD.status is distinct from 'approved'
       and kazsocial_request_outcome(NEW.tenant_id, NEW.id) is distinct from 'approved' then
        raise exception 'a request is approved only by its decisions';
    end if;
    if pg_trigger_depth() = 1
       and NEW.approvals_count is distinct from OLD.approvals_count then
        raise exception 'approvals are counted from decisions';
    end if;
    if pg_trigger_depth() > 1
       and NEW.approvals_count is distinct from OLD.approvals_count
       and NEW.approvals_count is distinct from
           kazsocial_matching_approvals(NEW.tenant_id, NEW.id) then
        raise exception 'approvals are counted from decisions';
    end if;
    if NEW.claimed_at is distinct from OLD.claimed_at then
        if OLD.claimed_at is not null then
            raise exception 'a claim is recorded once';
        end if;
        if OLD.status is distinct from 'approved'
           or NEW.status is distinct from 'approved'
           or OLD.executed_at is not null
           or not kazsocial_request_permits(OLD.tenant_id, OLD.id) then
            raise exception
                'a claim is recorded only for an approved request that still permits';
        end if;
    end if;
    if NEW.executed_at is distinct from OLD.executed_at then
        if OLD.executed_at is not null then
            raise exception 'an execution is recorded once';
        end if;
        if OLD.status is distinct from 'approved'
           or NEW.status is distinct from 'approved' then
            raise exception
                'an execution is recorded only for an approved request that still permits';
        end if;
        if OLD.claimed_at is null then
            raise exception 'an execution follows a claim';
        end if;
        if not kazsocial_approval_effect_done(OLD.tenant_id, OLD.id) then
            raise exception 'an execution is recorded only for an effect that was done';
        end if;
    end if;
    return NEW;
end;
$$;
