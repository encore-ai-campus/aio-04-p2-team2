create table if not exists accident.bang_posts (
  id bigint generated always as identity primary key,
  case_id text not null references accident.created_cases(id) on delete cascade,
  section text not null,
  title text not null default '',
  author_id text,
  text text not null,
  visible_to_all boolean not null default false,
  created_at timestamptz not null default now(),
  edited_at timestamptz,
  -- 다른 사람 댓글이 남아 있어 '삭제된 글입니다'로 둔 글
  removed_at timestamptz
);
create index if not exists bang_posts_case_section_idx on accident.bang_posts(case_id, section, id);

create table if not exists accident.bang_comments (
  id bigint generated always as identity primary key,
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  text text not null,
  author_id text,
  parent_id bigint references accident.bang_comments(id) on delete set null,
  -- 화면 예시 댓글에 단 답글이면 그 예시 번호
  example_parent_id integer,
  created_at timestamptz not null default now(),
  edited_at timestamptz
);
create index if not exists bang_comments_post_idx on accident.bang_comments(post_id, id);
create index if not exists bang_comments_parent_idx on accident.bang_comments(parent_id);

create table if not exists accident.bang_attachments (
  id bigint generated always as identity primary key,
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  name text not null,
  mime text not null,
  content bytea not null
);
create index if not exists bang_attachments_post_idx on accident.bang_attachments(post_id, id);

alter table accident.bang_posts enable row level security;
alter table accident.bang_comments enable row level security;
alter table accident.bang_attachments enable row level security;
revoke all on accident.bang_posts, accident.bang_comments, accident.bang_attachments from anon, authenticated;
