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

-- 사건 데이터. 예전 구조(공유·신고·사고일 기준 순번 표 등)가 남아 있으면 서버가 켜질 때 사건 데이터만 한 번 초기화하고
-- 이 파일과 accident_community.sql로 다시 만든다. 로그인 표(auth_*)는 그대로 둔다.
-- 사건번호: 데이터를 만든 날(한국 시간)-그날의 순번 5자리. 예) 20261213-00001, 다음 날은 00001부터 다시.
create table if not exists accident.created_cases (
  id text primary key,
  title text not null,
  accident_date date not null,
  case_number text not null unique,
  created_at timestamptz not null default now(),
  owner_id text
);
create index if not exists created_cases_owner_id_idx on accident.created_cases(owner_id);
-- 날짜별 마지막 사건번호 순번
create table if not exists accident.case_number_daily (
  created_on date primary key,
  last_value integer not null
);

create table if not exists accident.case_inputs (
  case_id text primary key references accident.created_cases(id) on delete cascade,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

-- 원본 파일은 이 표(content)에 바로 저장한다(Storage API 키 불필요).
create table if not exists accident.case_files (
  id text primary key,
  case_id text not null references accident.created_cases(id) on delete cascade,
  name text not null,
  title text not null,
  evidence_code text not null,
  mime text not null,
  size bigint not null,
  sha256 text not null,
  content bytea not null,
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

-- [분석 결과] AI 결과와 사람 확인 기록. kind: timeband, causemap, scene, ratio_ai 등. data: 결과·바로 앞 결과·확인·다름·바뀐 줄
create table if not exists accident.case_analysis (
  case_id text not null references accident.created_cases(id) on delete cascade,
  kind text not null,
  data jsonb not null,
  updated_at timestamptz not null default now(),
  primary key(case_id, kind)
);

create table if not exists accident.share_links (
  token_hash text primary key,
  case_id text not null references accident.created_cases(id) on delete cascade,
  created_at timestamptz not null default now(),
  label text not null,
  token_ciphertext bytea not null,
  revoked_at timestamptz
);
create index if not exists share_links_case_id_idx on accident.share_links(case_id);

alter table accident.created_cases enable row level security;
alter table accident.case_inputs enable row level security;
alter table accident.case_files enable row level security;
alter table accident.case_estimates enable row level security;
alter table accident.case_node_reviews enable row level security;
alter table accident.case_number_daily enable row level security;
alter table accident.case_analysis enable row level security;
alter table accident.share_links enable row level security;
alter table accident.auth_users enable row level security;
alter table accident.auth_sessions enable row level security;
alter table accident.auth_social_links enable row level security;

-- The Data API (anon/authenticated keys) has no access; only the backend's database connection does.
revoke all on all tables in schema accident from anon, authenticated;
