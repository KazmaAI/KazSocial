-- 0002 clears a deleted post. A deleted or removed author's stored posts go
-- too, and the wording of a note about a deleted post is not kept.

create function kazsocial_x_drop_author_posts(p_tenant uuid, p_account uuid, p_author text)
    returns void
    language plpgsql
    as $$
declare
    posts uuid[];
begin
    posts := array(
        select id from x_posts
        where tenant_id = p_tenant and x_account_id = p_account
          and author_x_user_id = p_author);
    delete from x_monitor_matches where tenant_id = p_tenant and post_id = any (posts);
    delete from x_posts where tenant_id = p_tenant and id = any (posts);
end;
$$;

create function kazsocial_x_on_author_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then
        return NEW;
    end if;
    if NEW.subject = 'person' then
        perform kazsocial_x_drop_author_posts(NEW.tenant_id, NEW.account_id, NEW.external_id);
    else
        update x_community_notes set summary = ''
            where tenant_id = NEW.tenant_id and x_post_id = NEW.external_id;
    end if;
    return NEW;
end;
$$;

create trigger conv_network_deletions_x_author
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_x_on_author_deletion();

create function kazsocial_x_before_author_delete()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_x_drop_author_posts(OLD.tenant_id, OLD.account_id, OLD.external_user_id);
    return OLD;
end;
$$;

create trigger conv_people_delete_x_posts
    before delete on conv_people
    for each row execute function kazsocial_x_before_author_delete();
