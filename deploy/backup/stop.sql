-- Every organisation of a restored database starts stopped: a send that was waiting when the backup
-- was taken may have left since. A person looks, then releases the stop switch.
insert into kill_switches (id, tenant_id, scope, scope_id, engaged, reason, engaged_at, via)
    select gen_random_uuid(), id, 'tenant', id, true,
        'Restored from a backup. Check, then release. استعيدت من نسخة احتياطية. تحقق ثم ارفع الإيقاف.',
        now(), 'restore'
    from tenants
    on conflict (tenant_id, scope, scope_id) do update
        set engaged = true, reason = excluded.reason, engaged_at = now(),
            released_by = null, released_at = null, via = excluded.via;
