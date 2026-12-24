-- 0028_template_body: the approved wording of a template.
--
-- A platform sends a template's own wording, whatever a draft says. So the
-- wording is recorded, and a draft that names a template is sent only when it
-- says exactly that: what a person approved and what was checked is what goes.

alter table conv_message_templates add column body text not null default '';

create function kazsocial_template_send_allowed(
    p_tenant uuid, p_account uuid, p_template uuid, p_text text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_message_templates
        where tenant_id = p_tenant
          and id = p_template
          and account_id = p_account
          and status = 'approved'
          and body <> ''
          and body = p_text);
$$;
