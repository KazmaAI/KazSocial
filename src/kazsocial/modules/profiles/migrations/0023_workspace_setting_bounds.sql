-- 0023_workspace_setting_bounds: a workspace's setting meets the same numeric
-- floors as the organisation's (0002_profile_rules).
create trigger workspace_settings_bound before insert or update on workspace_settings
    for each row execute function kazsocial_guard_setting_bound();
