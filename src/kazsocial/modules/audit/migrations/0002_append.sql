-- 0002_append: one entry at the head of an organisation's chain, inside the
-- transaction of the change it records.
--
-- row_hash is SHA-256 over the text of one jsonb object holding the entry and
-- prev_hash. jsonb writes its keys in one order, so the same entry always gives
-- the same text. The first entry names 32 zero bytes as its previous hash.
-- The lock makes one organisation's entries take turns.

create function kazsocial_audit_append(
    p_tenant uuid, p_actor_kind text, p_actor_id uuid, p_workspace uuid,
    p_action text, p_target_type text, p_target_id text, p_details jsonb, p_trace text)
    returns uuid
    language plpgsql
    as $$
declare
    v_id uuid := gen_random_uuid();
    v_seq bigint;
    v_prev bytea;
    v_at timestamptz;
    v_hash bytea;
begin
    perform pg_advisory_xact_lock(hashtextextended('kazsocial.audit:' || p_tenant::text, 0));
    select seq, row_hash into v_seq, v_prev from audit_log
        where tenant_id = p_tenant order by seq desc limit 1;
    v_seq := coalesce(v_seq, 0) + 1;
    v_prev := coalesce(v_prev, decode(repeat('00', 32), 'hex'));
    v_at := clock_timestamp();
    v_hash := sha256(convert_to(jsonb_build_object(
        'tenant_id', p_tenant, 'seq', v_seq,
        'occurred_at', to_char(v_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'actor_kind', p_actor_kind, 'actor_id', p_actor_id, 'workspace_id', p_workspace,
        'action', p_action, 'target_type', p_target_type, 'target_id', p_target_id,
        'trace_id', p_trace, 'details', p_details,
        'prev_hash', encode(v_prev, 'hex'))::text, 'UTF8'));
    insert into audit_log (
        id, tenant_id, seq, occurred_at, actor_kind, actor_id, workspace_id, action,
        target_type, target_id, trace_id, details, prev_hash, row_hash
    ) values (
        v_id, p_tenant, v_seq, v_at, p_actor_kind, p_actor_id, p_workspace, p_action,
        p_target_type, p_target_id, p_trace, p_details, v_prev, v_hash
    );
    return v_id;
end;
$$;
