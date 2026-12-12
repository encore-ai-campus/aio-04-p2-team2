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
alter table accident.bang_posts add column if not exists deleted_at timestamptz;
alter table accident.bang_posts add column if not exists visible_to_all boolean not null default false;
alter table accident.bang_posts add column if not exists removed_at timestamptz;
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
  example_parent_id integer,
  created_at timestamptz not null default now(),
  edited_at timestamptz
);
alter table accident.bang_comments add column if not exists author_id text;
alter table accident.bang_comments add column if not exists parent_id bigint references accident.bang_comments(id) on delete set null;
alter table accident.bang_comments add column if not exists example_parent_id integer;
alter table accident.bang_comments add column if not exists edited_at timestamptz;
create index if not exists bang_comments_post_idx on accident.bang_comments(post_id, id);
create index if not exists bang_comments_parent_idx on accident.bang_comments(parent_id);

alter table accident.bang_posts enable row level security;
alter table accident.bang_comments enable row level security;

create table if not exists accident.bang_attachments (
  id bigint generated always as identity primary key,
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  name text not null,
  mime text not null,
  content bytea not null
);
create index if not exists bang_attachments_post_idx on accident.bang_attachments(post_id, id);
alter table accident.bang_attachments enable row level security;
revoke all on accident.bang_posts, accident.bang_comments, accident.bang_attachments from anon, authenticated;

create table if not exists accident.bang_post_shares (
  token_hash text primary key,
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  source_share_hash text
);
create index if not exists bang_post_shares_post_idx on accident.bang_post_shares(post_id);

create table if not exists accident.bang_post_reports (
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  reporter_id text not null,
  reason text not null,
  created_at timestamptz not null default now(),
  primary key(post_id, reporter_id)
);
alter table accident.bang_post_shares enable row level security;
alter table accident.bang_post_reports enable row level security;
revoke all on accident.bang_post_shares, accident.bang_post_reports from anon, authenticated;

create table if not exists accident.bang_comment_reports (
  post_id bigint not null references accident.bang_posts(id) on delete cascade,
  comment_key text not null,
  reporter_id text not null,
  reason text not null,
  created_at timestamptz not null default now(),
  primary key(post_id, comment_key, reporter_id)
);
alter table accident.bang_comment_reports enable row level security;
revoke all on accident.bang_comment_reports from anon, authenticated;
