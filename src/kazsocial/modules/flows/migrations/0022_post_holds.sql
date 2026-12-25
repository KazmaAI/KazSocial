-- A new post can be held for quiet hours like a reply, and it answers no
-- message: its hold is named by the draft. A message's hold still goes with
-- the message.
alter table flow_holds drop constraint flow_holds_tenant_id_interaction_id_fkey;

create function kazsocial_flows_holds_go()
    returns trigger
    language plpgsql
    as $$
begin
    delete from flow_holds where tenant_id = OLD.tenant_id and interaction_id = OLD.id;
    return OLD;
end;
$$;

create trigger conv_interactions_holds_go
    after delete on conv_interactions
    for each row execute function kazsocial_flows_holds_go();
