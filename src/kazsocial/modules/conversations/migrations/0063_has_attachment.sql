-- Something came with the message that nothing here can see. Only the fact is kept.
alter table conv_interactions add column has_attachment boolean not null default false;
