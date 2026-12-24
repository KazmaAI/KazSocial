-- 0031_release_revision: cleaning up after the old words never clears new ones.
--
-- A claim records the revision of the words it was taken for. While the work
-- still waits to answer the words as they are now (edited during the claim, or
-- edited since the claim), a release leaves them. Their expiry still bounds
-- how long they stay.

alter table conv_intake_work add column claimed_revision integer;

create or replace function kazsocial_release_interaction_text(p_tenant uuid, p_interaction uuid)
    returns void
    language plpgsql
    as $$
begin
    -- The message first, then its work: the order an edit takes them in.
    perform 1 from conv_interactions
        where tenant_id = p_tenant and id = p_interaction
        for update;
    update conv_interactions i
        set text = ''
        where i.tenant_id = p_tenant
          and i.id = p_interaction
          and i.visibility = 'private'
          and not kazsocial_private_text_consented(
              i.tenant_id, i.consent_record_id, kazsocial_person_digest(i.tenant_id, i.person_id))
          and not exists (
              select 1 from conv_intake_work w
              where w.tenant_id = i.tenant_id and w.interaction_id = i.id
                and w.status in ('pending', 'claimed')
                and (w.again
                     or (i.revision > 0 and w.claimed_revision is distinct from i.revision)));
end;
$$;
