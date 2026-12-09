-- Run once in the Supabase SQL Editor. Keep this schema private to the backend
-- until Supabase Auth and per-user RLS policies are implemented.
create schema if not exists accident;

create table if not exists accident.created_cases (
  id text primary key,
  title text not null,
  accident_date date not null,
  created_at timestamptz not null default now(),
  owner_id text
);
-- Existing projects: add the owner column (dev account id until real login). Null = shared legacy case.
alter table accident.created_cases add column if not exists owner_id text;
create index if not exists created_cases_owner_id_idx on accident.created_cases(owner_id);

create table if not exists accident.case_inputs (
  case_id text primary key references accident.created_cases(id) on delete cascade,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists accident.case_files (
  id text primary key,
  case_id text not null references accident.created_cases(id) on delete cascade,
  name text not null,
  title text not null,
  evidence_code text not null,
  mime text not null,
  size bigint not null,
  sha256 text not null,
  storage_path text not null unique,
  created_at timestamptz not null default now()
);
create index if not exists case_files_case_id_idx on accident.case_files(case_id);

create table if not exists accident.case_estimates (
  file_id text primary key references accident.case_files(id) on delete cascade,
  case_id text not null references accident.created_cases(id) on delete cascade,
  data jsonb not null,
  confirmed_at timestamptz,
  updated_at timestamptz not null default now()
);

create table if not exists accident.case_node_reviews (
  case_id text not null references accident.created_cases(id) on delete cascade,
  node_id text not null,
  fingerprint text not null,
  confirmed_at timestamptz not null default now(),
  primary key(case_id, node_id)
);

create table if not exists accident.share_links (
  token_hash text primary key,
  case_id text not null references accident.created_cases(id) on delete cascade,
  created_at timestamptz not null default now()
);
create index if not exists share_links_case_id_idx on accident.share_links(case_id);

alter table accident.created_cases enable row level security;
alter table accident.case_inputs enable row level security;
alter table accident.case_files enable row level security;
alter table accident.case_estimates enable row level security;
alter table accident.case_node_reviews enable row level security;
alter table accident.share_links enable row level security;

grant usage on schema accident to service_role;
grant all on all tables in schema accident to service_role;
revoke all on all tables in schema accident from anon, authenticated;

-- Uploaded originals are private and are served only through the backend.
insert into storage.buckets(id, name, public, file_size_limit)
values ('case-originals', 'case-originals', false, 104857600)
on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit;

notify pgrst, 'reload schema';
