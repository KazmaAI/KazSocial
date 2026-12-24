-- 0010_connection_adapter: a connection written without an adapter keeps the
-- old reading, where the kind was the adapter's name. A row that names one
-- keeps it. Nothing is dropped.

create function kazsocial_connection_adapter()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.adapter is null then
        NEW.adapter := NEW.kind;
    end if;
    return NEW;
end;
$$;

create trigger channel_connections_adapter
    before insert or update on channel_connections
    for each row execute function kazsocial_connection_adapter();
