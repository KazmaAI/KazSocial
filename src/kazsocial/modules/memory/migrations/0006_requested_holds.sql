-- A network's deletion takes memory whatever is held. An erasure on request does not take what a hold
-- on audience memory keeps.

drop trigger conv_network_deletions_memory on conv_network_deletions;
create trigger conv_network_deletions_memory
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row when (not kazsocial_requested_held(
        NEW.tenant_id, NEW.account_id, NEW.external_id, 'audience_memory'))
    execute function kazsocial_memory_on_network_deletion();
