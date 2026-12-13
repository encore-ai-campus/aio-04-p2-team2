-- Run once in the Supabase SQL Editor. The backend connects with the PostgreSQL URL
-- (SUPABASE_URL in .env), not an API key. Keep this schema private to the backend
-- because authentication and case ownership checks run in the backend.
create schema if not exists accident;

create table if not exists accident.auth_users (
  id text primary key,
  provider text not null,
  provider_user_id text not null,
  email_ciphertext bytea not null,
  nickname text,
  nickname_key text unique,
  created_at timestamptz not null default now(),
  unique(provider, provider_user_id)
);
create table if not exists accident.auth_sessions (
  token_hash text primary key,
  user_id text not null references accident.auth_users(id) on delete cascade,
  expires_at timestamptz not null,
  access_ciphertext bytea,
  refresh_ciphertext bytea,
  access_expires_at timestamptz,
  last_seen_at timestamptz
);
alter table accident.auth_sessions add column if not exists access_ciphertext bytea;
alter table accident.auth_sessions add column if not exists refresh_ciphertext bytea;
alter table accident.auth_sessions add column if not exists access_expires_at timestamptz;
-- last use, for the 7-day idle expiry
alter table accident.auth_sessions add column if not exists last_seen_at timestamptz;
create index if not exists auth_sessions_user_id_idx on accident.auth_sessions(user_id);
create table if not exists accident.auth_social_links (
  user_id text not null references accident.auth_users(id) on delete cascade,
  provider text not null,
  identity_id text not null unique,
  primary key(user_id, provider)
);

create table if not exists accident.created_cases (
  id text primary key,
  title text not null,
  accident_date date not null,
  case_number text unique,
  created_at timestamptz not null default now(),
  owner_id text
);
-- Existing projects: add the owner column (dev account id until real login). Null = shared legacy case.
alter table accident.created_cases add column if not exists owner_id text;
alter table accident.created_cases add column if not exists case_number text;
create unique index if not exists created_cases_case_number_idx on accident.created_cases(case_number);
-- 사건번호: 데이터를 만든 날(한국 시간)-그날의 순번 5자리. 예) 20261213-00001, 다음 날은 00001부터 다시.
-- 날짜별 마지막 순번을 case_number_daily에 둔다. 이 표가 없던 DB(예전 사고일 기준 번호)는 처음 한 번 만든 날 기준으로 다시 매긴다.
-- (서버도 시작할 때 같은 일을 한다: backend/app/db/postgres_store.py _ensure_case_number_schema)
do $$
begin
  perform pg_advisory_xact_lock(hashtext('dma_case_number_daily'));
  if to_regclass('accident.case_number_daily') is null then
    create table accident.case_number_daily (created_on date primary key, last_value integer not null);
    update accident.created_cases set case_number = null;
    update accident.created_cases c
      set case_number = to_char(numbered.day, 'YYYYMMDD') || '-' || lpad(numbered.n::text, 5, '0')
      from (select id, (created_at at time zone 'Asia/Seoul')::date as day,
              row_number() over (partition by (created_at at time zone 'Asia/Seoul')::date order by created_at, id) as n
            from accident.created_cases) numbered
      where c.id = numbered.id;
    insert into accident.case_number_daily(created_on, last_value)
      select (created_at at time zone 'Asia/Seoul')::date, count(*) from accident.created_cases
      group by (created_at at time zone 'Asia/Seoul')::date;
  end if;
end $$;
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
  storage_path text unique,
  content bytea,
  created_at timestamptz not null default now()
);
create index if not exists case_files_case_id_idx on accident.case_files(case_id);
-- Existing projects: originals are stored in the table (no Storage API key needed).
alter table accident.case_files add column if not exists content bytea;
alter table accident.case_files alter column storage_path drop not null;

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
    created_at timestamptz not null default now(),
    label text not null default '기존 공유 링크',
    token_ciphertext bytea,
    revoked_at timestamptz
);
alter table accident.share_links add column if not exists label text not null default '기존 공유 링크';
alter table accident.share_links add column if not exists token_ciphertext bytea;
alter table accident.share_links add column if not exists revoked_at timestamptz;
create index if not exists share_links_case_id_idx on accident.share_links(case_id);

alter table accident.created_cases enable row level security;
alter table accident.case_inputs enable row level security;
alter table accident.case_files enable row level security;
alter table accident.case_estimates enable row level security;
alter table accident.case_node_reviews enable row level security;
alter table accident.share_links enable row level security;
alter table accident.auth_users enable row level security;
alter table accident.auth_sessions enable row level security;
alter table accident.auth_social_links enable row level security;

-- The Data API (anon/authenticated keys) has no access; only the backend's database connection does.
revoke all on all tables in schema accident from anon, authenticated;
