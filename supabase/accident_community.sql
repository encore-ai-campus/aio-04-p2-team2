create table if not exists accident.bang_posts (
  id bigint generated always as identity primary key,
  case_id text not null references accident.created_cases(id) on delete cascade,
  section text not null,
  title text not null default '',
  author_id text,
  text text not null,
  created_at timestamptz not null default now(),
  edited_at timestamptz
);
alter table accident.bang_posts add column if not exists title text not null default '';
alter table accident.bang_posts add column if not exists author_id text;
alter table accident.bang_posts add column if not exists edited_at timestamptz;
create index if not exists bang_posts_case_section_idx on accident.bang_posts(case_id, section, id);

create table if not exists accident.bang_comments (
  id bigint generated always as identity primary key,
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  text text not null,
  author_id text,
  parent_id bigint references accident.bang_comments(id) on delete set null,
  created_at timestamptz not null default now(),
  edited_at timestamptz
);
alter table accident.bang_comments add column if not exists author_id text;
alter table accident.bang_comments add column if not exists parent_id bigint references accident.bang_comments(id) on delete set null;
alter table accident.bang_comments add column if not exists edited_at timestamptz;
create index if not exists bang_comments_post_idx on accident.bang_comments(post_id, id);
create index if not exists bang_comments_parent_idx on accident.bang_comments(parent_id);

alter table accident.bang_posts enable row level security;
alter table accident.bang_comments enable row level security;
revoke all on accident.bang_posts, accident.bang_comments from anon, authenticated;
