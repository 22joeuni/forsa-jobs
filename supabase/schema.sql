-- ============================================================================
-- Forsa Jobs — Supabase schema
-- Run in the Supabase SQL editor (or `supabase db push`).
-- Safe to re-run: every object is created with IF NOT EXISTS.
-- ============================================================================

-- Jobs collected from the public feeds -------------------------------------
create table if not exists public.jobs (
  id              text primary key,              -- "<source>-<source id>"
  title           text not null,
  company         text,
  company_logo    text,
  location        text,
  country         text,
  remote          text check (remote in ('remote', 'onsite', 'hybrid')),
  category        text,
  seniority       text check (seniority in ('intern', 'junior', 'mid', 'senior', 'lead')),
  employment_type text,
  skills          text[] default '{}',
  salary          text,
  description     text,
  url             text,
  source          text not null,
  posted_at       timestamptz,
  first_seen_at   timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create index if not exists jobs_posted_at_idx  on public.jobs (posted_at desc);
create index if not exists jobs_country_idx    on public.jobs (country);
create index if not exists jobs_category_idx   on public.jobs (category);
create index if not exists jobs_remote_idx     on public.jobs (remote);
create index if not exists jobs_source_idx     on public.jobs (source);
create index if not exists jobs_skills_idx     on public.jobs using gin (skills);
create index if not exists jobs_search_idx     on public.jobs
  using gin (to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(company, '') || ' ' || coalesce(description, '')));

-- Subscribers and plans -----------------------------------------------------
create table if not exists public.profiles (
  id              uuid primary key references auth.users on delete cascade,
  full_name       text,
  telegram_chat_id text,
  plan            text not null default 'free' check (plan in ('free', 'pro', 'business')),
  plan_renews_at  timestamptz,
  created_at      timestamptz not null default now()
);

-- Saved searches: one row per user alert rule ------------------------------
create table if not exists public.saved_searches (
  id              uuid primary key default gen_random_uuid(),
  user_id         uuid not null references auth.users on delete cascade,
  name            text not null,
  filters         jsonb not null default '{}'::jsonb,   -- {q, category, country, remote, seniority, source, since}
  telegram_chat_id text,
  active          boolean not null default true,
  last_run_at     timestamptz,
  created_at      timestamptz not null default now()
);

create index if not exists saved_searches_user_idx on public.saved_searches (user_id);

-- De-duplication for Telegram alerts --------------------------------------
create table if not exists public.alerts_sent (
  id          bigint generated always as identity primary key,
  search_id   uuid not null references public.saved_searches on delete cascade,
  job_id      text not null references public.jobs on delete cascade,
  sent_at     timestamptz not null default now(),
  unique (search_id, job_id)
);

-- Daily stats view used by the dashboard header ----------------------------
create or replace view public.jobs_daily as
select date_trunc('day', posted_at) as day,
       count(*)                     as jobs,
       count(distinct country)      as countries,
       count(distinct company)      as companies
from public.jobs
group by 1
order by 1 desc;

-- Keep updated_at fresh ----------------------------------------------------
create or replace function public.touch_updated_at()
returns trigger language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists jobs_touch_updated_at on public.jobs;
create trigger jobs_touch_updated_at
before update on public.jobs
for each row execute function public.touch_updated_at();

-- Row level security -------------------------------------------------------
alter table public.jobs          enable row level security;
alter table public.profiles      enable row level security;
alter table public.saved_searches enable row level security;
alter table public.alerts_sent   enable row level security;

-- Jobs are public read-only data.
drop policy if exists "jobs are public" on public.jobs;
create policy "jobs are public" on public.jobs for select using (true);

-- Users only see and change their own profile / searches.
drop policy if exists "own profile" on public.profiles;
create policy "own profile" on public.profiles
  for all using (auth.uid() = id) with check (auth.uid() = id);

drop policy if exists "own saved searches" on public.saved_searches;
create policy "own saved searches" on public.saved_searches
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- alerts_sent is written by the service role (n8n) only; users may read theirs.
drop policy if exists "own alerts" on public.alerts_sent;
create policy "own alerts" on public.alerts_sent
  for select using (
    exists (
      select 1 from public.saved_searches s
      where s.id = alerts_sent.search_id and s.user_id = auth.uid()
    )
  );

-- Convenience: newest jobs for a filter, used by the dashboard when it is
-- connected to Supabase instead of the static JSON file.
create or replace function public.newest_jobs(
  p_country text default null,
  p_category text default null,
  p_remote text default null,
  p_limit int default 50
)
returns setof public.jobs
language sql stable as $$
  select *
  from public.jobs
  where (p_country is null or country = p_country)
    and (p_category is null or category = p_category)
    and (p_remote is null or remote = p_remote)
  order by posted_at desc
  limit least(coalesce(p_limit, 50), 200);
$$;
