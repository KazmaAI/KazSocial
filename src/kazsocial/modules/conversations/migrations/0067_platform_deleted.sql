-- A post of ours that its platform reports deleted is shown as deleted.
create function kazsocial_publication_gone()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_publications set state = 'deleted'
        where tenant_id = NEW.tenant_id and account_id = NEW.account_id
          and external_id = NEW.external_id and state = 'published';
    return NEW;
end;
$$;

create trigger conv_network_deletions_publication
    after insert or update of kind on conv_network_deletions
    for each row when (NEW.subject = 'content' and NEW.kind = 'deleted')
    execute function kazsocial_publication_gone();
