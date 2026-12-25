-- The agent's port speaks in run statuses, step kinds and draft kinds.
-- Rows already stored keep the older words (succeeded, timed_out, retrieval).

alter table agent_runs drop constraint agent_runs_status_check;
alter table agent_runs add constraint agent_runs_status_check
    check (status in (
        'queued', 'running', 'waiting_for_approval', 'done', 'failed', 'cancelled',
        'limit_reached', 'escalated', 'succeeded', 'refused', 'timed_out'
    ));

alter table agent_runs add column draft_kind text
    check (draft_kind is null or draft_kind in (
        'reply', 'post', 'thread', 'quote', 'dm', 'staff_answer'));
alter table agent_runs add column limit_kind text
    check (limit_kind is null or limit_kind in (
        'time', 'input_tokens', 'output_tokens', 'cost', 'steps', 'tool_calls'));
alter table agent_runs add column prompt_version_id uuid;
alter table agent_runs add column cached_input_tokens integer not null default 0;
alter table agent_runs add column cache_write_tokens integer not null default 0;
alter table agent_runs add column reasoning_tokens integer not null default 0;
alter table agent_runs
    add constraint agent_runs_prompt_version_fkey
    foreign key (tenant_id, prompt_version_id)
    references prompt_versions (tenant_id, id) on delete set null (prompt_version_id);

alter table agent_steps drop constraint agent_steps_kind_check;
alter table agent_steps add constraint agent_steps_kind_check
    check (kind in (
        'model_call', 'tool_call', 'memory_read', 'knowledge_read', 'language',
        'injection_screen', 'review', 'grounding_check', 'moderation', 'escalation',
        'retrieval', 'approval', 'decision', 'note'
    ));
alter table agent_steps add column model text;
alter table agent_steps add column input_tokens integer not null default 0;
alter table agent_steps add column output_tokens integer not null default 0;
alter table agent_steps add column error_code text;

alter table tool_calls add column decision text
    check (decision is null or decision in ('allow', 'ask', 'deny'));

alter table prompts add column title_en text not null default '';
alter table prompts add column title_ar text not null default '';
alter table prompts add column role text not null default 'drafting'
    check (role in (
        'drafting', 'replying', 'classification', 'embeddings', 'reranking', 'moderation',
        'translation', 'vision', 'speech_to_text', 'text_to_speech', 'image_generation',
        'summarisation', 'extraction', 'reviewing', 'judging', 'agent', 'ocr'
    ));
