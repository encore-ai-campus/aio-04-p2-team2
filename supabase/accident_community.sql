create table if not exists accident.bang_posts (
  id bigint generated always as identity primary key,
  case_id text not null references accident.created_cases(id) on delete cascade,
  section text not null,
  title text not null default '',
  text text not null,
  created_at timestamptz not null default now()
);
alter table accident.bang_posts add column if not exists title text not null default '';
create index if not exists bang_posts_case_section_idx on accident.bang_posts(case_id, section, id);

create table if not exists accident.bang_comments (
  id bigint generated always as identity primary key,
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  text text not null,
  created_at timestamptz not null default now()
);
create index if not exists bang_comments_post_idx on accident.bang_comments(post_id, id);

alter table accident.bang_posts enable row level security;
alter table accident.bang_comments enable row level security;
revoke all on accident.bang_posts, accident.bang_comments from anon, authenticated;
