-- A deleted workspace takes its model routes and budgets with it. Setting workspace_id
-- to null would have turned one team's budget and routes into the organisation's.
alter table model_routes drop constraint model_routes_tenant_id_workspace_id_fkey;
alter table model_routes add constraint model_routes_tenant_id_workspace_id_fkey
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete cascade;
alter table model_budgets drop constraint model_budgets_tenant_id_workspace_id_fkey;
alter table model_budgets add constraint model_budgets_tenant_id_workspace_id_fkey
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete cascade;
