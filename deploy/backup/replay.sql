-- Erases again in a restored database what the erasure list names. Run by restore.sh, which
-- copies the list into the container first.
begin;
create temp table replay_deletions (
    tenant_id uuid, account_id uuid, external_id text, subject text, kind text,
    network_at timestamptz, platform_at timestamptz, lifted_at timestamptz) on commit drop;
create temp table replay_ledger (
    tenant_id uuid, subject_kind text, subject_hash bytea, keys bytea[], forms text[],
    scope text, person_id uuid, reason text, created_at timestamptz) on commit drop;
\copy replay_deletions from '/tmp/kazsocial-erasures/deletions.csv' with (format csv)
\copy replay_ledger from '/tmp/kazsocial-erasures/ledger.csv' with (format csv)

-- A network deletion erases by the table's own trigger. An account the restored database does not
-- have holds nothing to erase.
do $$
declare
    said record;
begin
    for said in
        select d.* from replay_deletions d
        join conv_accounts a on a.tenant_id = d.tenant_id and a.id = d.account_id
        order by d.subject, d.external_id
    loop
        perform set_config('kazsocial.tenant_id', said.tenant_id::text, true);
        perform kazsocial_note_deletion(
            said.tenant_id, said.account_id, said.external_id, said.subject, said.kind,
            said.network_at, said.platform_at);
        if said.lifted_at is not null then
            update conv_network_deletions set lifted_at = greatest(said.lifted_at, network_at)
                where tenant_id = said.tenant_id and account_id = said.account_id
                  and external_id = said.external_id and subject = said.subject
                  and lifted_at is null;
        end if;
    end loop;
end;
$$;

-- A forget the backup did not have is left unapplied, for the application to apply.
insert into forget_ledger
    (id, tenant_id, subject_kind, subject_hash, keys, forms, scope, person_id, reason, created_at)
    select gen_random_uuid(), r.tenant_id, r.subject_kind, r.subject_hash, r.keys, r.forms,
        r.scope, r.person_id, r.reason, r.created_at
    from replay_ledger r
    where exists (select 1 from tenants t where t.id = r.tenant_id)
    on conflict (tenant_id, subject_kind, subject_hash, scope) do update
        set keys = array(select distinct k from unnest(forget_ledger.keys || excluded.keys) as k),
            applied_at = null
        where not (excluded.keys <@ forget_ledger.keys);
commit;
