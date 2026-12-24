-- 0009_review_recipients: a draft is shown only to someone who may decide it.
--
-- The desk used to send the text to every linked member. The approval guard
-- refused the decision afterwards, which does not take the text back.
-- A member may be shown the request only when the same block that guards a
-- decision is clear, and when that member meets the policy's required roles.
-- A missing request, an inactive member and a role for another account are
-- not eligible. The decision-time check stays in place.

create function kazsocial_member_may_review(p_tenant uuid, p_member uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select kazsocial_approval_block(p_tenant, p_member, p_request) is null
       and kazsocial_member_meets_required_roles(p_tenant, p_member, null, p_request);
$$;
