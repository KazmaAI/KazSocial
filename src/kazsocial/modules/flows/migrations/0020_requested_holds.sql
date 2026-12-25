-- A network's deletion takes runs and answer slots whatever is held. An erasure on request does not
-- take what a hold on flows keeps.

drop trigger conv_network_deletions_flows on conv_network_deletions;
create trigger conv_network_deletions_flows
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row when (not kazsocial_requested_held(
        NEW.tenant_id, NEW.account_id, NEW.external_id, 'flows'))
    execute function kazsocial_flows_on_network_deletion();
