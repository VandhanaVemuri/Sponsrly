-- sponsrly database schema
-- Paste into Supabase: Dashboard -> SQL Editor -> New query -> Run.

-- needed for fast title search
create extension if not exists pg_trgm;

-- ---------- visa data (public, read-only for users) ----------

create table if not exists public.h1b_employer_years (
  employer_key  text    not null,          -- normalized name, e.g. "google"
  fiscal_year   int     not null,
  display_name  text    not null,
  approvals     int     not null default 0,
  denials       int     not null default 0,
  primary key (employer_key, fiscal_year)
);

-- One row per employer, same shape the backend's LocalStore produces.
create or replace view public.h1b_sponsors as
with latest as (
  select distinct on (employer_key) employer_key, fiscal_year, approvals, display_name
  from public.h1b_employer_years
  order by employer_key, fiscal_year desc
)
select
  y.employer_key,
  l.display_name,
  l.fiscal_year                                   as latest_fiscal_year,
  l.approvals                                     as latest_approvals,
  sum(y.approvals)::int                           as total_approvals,
  case when sum(y.approvals + y.denials) > 0
       then round(sum(y.approvals)::numeric / sum(y.approvals + y.denials), 3) end as approval_rate,
  (select json_agg(json_build_object('fy', z.fiscal_year, 'approvals', z.approvals, 'denials', z.denials)
                   order by z.fiscal_year)
     from (select * from public.h1b_employer_years z2
           where z2.employer_key = y.employer_key
           order by fiscal_year desc limit 6) z)  as by_year
from public.h1b_employer_years y
join latest l using (employer_key)
group by y.employer_key, l.display_name, l.fiscal_year, l.approvals;

-- ---------- jobs (public, read-only for users) ----------

create table if not exists public.jobs (
  id                    text primary key,          -- "greenhouse:stripe:12345"
  source                text not null,
  source_id             text not null,
  company               text not null,
  company_key           text not null,
  title                 text not null,
  location              text,
  url                   text not null,             -- where students apply
  description           text,
  posted_at             timestamptz,
  remote                boolean default false,
  department            text,
  salary                text,
  extra                 jsonb default '{}'::jsonb,
  is_us                 boolean default true,
  level                 text,                      -- internship | entry | mid | senior
  skills                text[] default '{}',
  sponsorship_status    text,                      -- friendly | unclear | blocked
  sponsorship_reasons   text[] default '{}',
  h1b_total_approvals   int default 0,
  h1b_latest_approvals  int default 0,
  active                boolean default true,
  fetched_at            timestamptz default now()
);

-- Fingerprint of the posting, so the hourly update can skip jobs that did not change.
alter table public.jobs add column if not exists content_hash text;

create index if not exists jobs_feed_idx on public.jobs (active, is_us, sponsorship_status, posted_at desc);
create index if not exists jobs_company_idx on public.jobs (company_key);
create index if not exists jobs_title_trgm on public.jobs using gin (title gin_trgm_ops);

-- ---------- per-student data (private) ----------

create table if not exists public.profiles (
  id            uuid primary key references auth.users on delete cascade,
  email         text,
  full_name     text,
  is_student    boolean default false,     -- true when they signed up with a .edu email
  visa_status   text,                      -- e.g. 'F-1', 'F-1 OPT', 'F-1 STEM OPT'
  stem_degree   boolean,
  opt_start     date,
  opt_unemployment_days_used int default 0,
  created_at    timestamptz default now()
);

-- OPT tracker: {"opt": {"start", "end", "stem", "jobs": [...]}, "updated_at"}. Written by frontend/lib/optStorage.ts.
alter table public.profiles add column if not exists opt_tracker jsonb;

create table if not exists public.resumes (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users on delete cascade,
  filename    text,
  text        text not null,
  is_primary  boolean default true,
  created_at  timestamptz default now()
);

create table if not exists public.applications (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users on delete cascade,
  job_id      text not null references public.jobs on delete cascade,
  status      text not null default 'applied',   -- saved | applied | interview | offer | rejected
  applied_at  timestamptz default now(),
  notes       text,
  unique (user_id, job_id)
);

-- Create a profile automatically when someone signs up.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, email, is_student)
  values (new.id, new.email, lower(new.email) like '%.edu');
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------- row level security ----------

alter table public.jobs enable row level security;
alter table public.h1b_employer_years enable row level security;
alter table public.profiles enable row level security;
alter table public.resumes enable row level security;
alter table public.applications enable row level security;

-- Anyone can read jobs and visa data. Only the backend (service key) writes them.
drop policy if exists "jobs readable" on public.jobs;
create policy "jobs readable" on public.jobs for select using (true);
drop policy if exists "h1b readable" on public.h1b_employer_years;
create policy "h1b readable" on public.h1b_employer_years for select using (true);

-- Students only see and change their own rows.
drop policy if exists "own profile" on public.profiles;
create policy "own profile" on public.profiles for all using (auth.uid() = id) with check (auth.uid() = id);
drop policy if exists "own resumes" on public.resumes;
create policy "own resumes" on public.resumes for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
drop policy if exists "own applications" on public.applications;
create policy "own applications" on public.applications for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- ---------- mock interviews ----------
-- One row per finished interview: the score, Ava's feedback and the conversation.
create table if not exists public.interviews (
  id uuid primary key,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  created_at timestamptz not null default now(),
  role text not null,
  company text not null default '',
  minutes int not null,
  score int not null check (score between 1 and 10),
  feedback jsonb not null,
  transcript jsonb not null
);
create index if not exists interviews_user_created on public.interviews (user_id, created_at desc);
alter table public.interviews enable row level security;
drop policy if exists "own interviews" on public.interviews;
create policy "own interviews" on public.interviews for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
grant select, insert, update, delete on public.interviews to authenticated;
