-- A released hold: the escalation wording it kept is cleared by the next run.

create trigger conv_interactions_sweep_escalations
    after update of derived_swept_releases on conv_interactions
    for each row execute function kazsocial_erase_escalation_text();
