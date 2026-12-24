-- 0019_publication_repair: the unsettled publications, and the attempts of one effect.

create index conv_publications_unsettled_idx
    on conv_publications (tenant_id, updated_at, id)
    where state in ('pending', 'outcome_unknown');
create index conv_publications_effect_idx on conv_publications (tenant_id, effect_id);
