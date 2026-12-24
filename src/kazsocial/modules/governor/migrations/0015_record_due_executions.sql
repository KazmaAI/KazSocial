-- 0015_record_due_executions: the record that a fault or a dead worker left out.
--
-- Every claimed, approved request whose own send is done in the journal gets
-- its execution here: in the transaction of a reconciliation, and again on the
-- worker's pass. The guard of 0014 still decides each row.

create index approval_requests_unrecorded_idx on approval_requests (tenant_id)
    where claimed_at is not null and executed_at is null;

create function kazsocial_record_due_executions(p_tenant uuid)
    returns integer
    language plpgsql
    as $$
declare
    recorded integer;
begin
    update approval_requests
        set executed_at = now()
        where tenant_id = p_tenant
          and claimed_at is not null
          and executed_at is null
          and status = 'approved'
          and kazsocial_approval_effect_done(tenant_id, id);
    get diagnostics recorded = row_count;
    return recorded;
end;
$$;
