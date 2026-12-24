-- A passed expiry is not a later update. A read and the cleanup job clear
-- the text themselves. Setting the text to empty does not enter the consent
-- check, so the clear is allowed when the right to keep the text is gone.

create function kazsocial_clear_expired_private_text(p_tenant uuid)
    returns integer
    language plpgsql
    as $$
declare
    cleared integer;
begin
    update conv_interactions
        set text = ''
        where tenant_id = p_tenant
          and visibility = 'private'
          and text <> ''
          and text_expires_at is not null
          and text_expires_at <= now()
          and not kazsocial_private_text_consented(
              tenant_id, consent_record_id,
              kazsocial_person_digest(tenant_id, person_id));
    get diagnostics cleared = row_count;
    return cleared;
end;
$$;

create function kazsocial_read_interaction_text(p_tenant uuid, p_interaction uuid)
    returns void
    language plpgsql
    as $$
begin
    update conv_interactions
        set text = ''
        where tenant_id = p_tenant
          and id = p_interaction
          and visibility = 'private'
          and text <> ''
          and text_expires_at is not null
          and text_expires_at <= now()
          and not kazsocial_private_text_consented(
              tenant_id, consent_record_id,
              kazsocial_person_digest(tenant_id, person_id));
end;
$$;
