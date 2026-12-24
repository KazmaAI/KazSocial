-- 0015_drop_send_tried: every approved send now asks whether its approval ran
-- out, so no run needs to remember an earlier try.

alter table flow_runs drop column send_tried_at;
