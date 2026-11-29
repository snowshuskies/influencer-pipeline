-- Influencer pipeline database. Paste this whole file into
-- Supabase > SQL Editor > New query, then press Run. Safe to run twice.

create table if not exists public.posts (
  id            uuid primary key default gen_random_uuid(),
  persona       text not null default 'mara',
  day           int,                       -- day number in the content calendar
  scheduled_at  timestamptz not null,
  format        text not null check (format in ('photo','carousel','reel')),
  platforms     text[] not null default '{instagram,tiktok}',
  title         text,
  caption       text not null,
  hashtags      text[] not null default '{}',
  shots         jsonb not null default '[]', -- [{prompt, aspect}] one per image
  video         jsonb,                       -- {prompt, seconds, aspect} for reels
  sponsored     boolean not null default false,
  status        text not null default 'planned'
                check (status in ('planned','generating','generated','qa_failed','ready',
                                  'approved','rejected','publishing','published','failed')),
  media_urls    text[] not null default '{}',
  qa            jsonb,                       -- {score, same_person, problems[]}
  attempts      int not null default 0,
  review_note   text,
  approved_at   timestamptz,
  ig_media_id   text,
  ig_permalink  text,
  tiktok_done   boolean not null default false,
  error         text,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index if not exists posts_status_idx on public.posts (status, scheduled_at);

create table if not exists public.post_stats (
  post_id     uuid references public.posts(id) on delete cascade,
  taken_at    date not null default current_date,
  reach       int, likes int, comments int, saves int, shares int, views int,
  primary key (post_id, taken_at)
);

create table if not exists public.settings (
  key   text primary key,
  value jsonb not null
);
insert into public.settings (key, value) values
  ('autopilot', 'false'::jsonb),
  ('paused', 'false'::jsonb),
  ('min_qa_score', '8'::jsonb)
on conflict (key) do nothing;

-- Who may use the approval page. Put YOUR sign-in email here (one row per person).
create table if not exists public.approvers (email text primary key);
-- insert into public.approvers (email) values ('you@example.com');

create or replace function public.touch() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;
drop trigger if exists posts_touch on public.posts;
create trigger posts_touch before update on public.posts for each row execute function public.touch();

-- Security: the pipeline uses the secret service key (bypasses these rules).
-- The phone approval page signs in by email link and can only touch rows if
-- the signed-in email is in approvers.
alter table public.posts      enable row level security;
alter table public.post_stats enable row level security;
alter table public.settings   enable row level security;
alter table public.approvers  enable row level security;

create or replace function public.is_approver() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.approvers where email = (auth.jwt() ->> 'email'))
$$;

drop policy if exists approver_read_posts on public.posts;
create policy approver_read_posts on public.posts for select to authenticated using (public.is_approver());
drop policy if exists approver_update_posts on public.posts;
create policy approver_update_posts on public.posts for update to authenticated
  using (public.is_approver()) with check (public.is_approver());
drop policy if exists approver_read_stats on public.post_stats;
create policy approver_read_stats on public.post_stats for select to authenticated using (public.is_approver());
drop policy if exists approver_settings on public.settings;
create policy approver_settings on public.settings for all to authenticated
  using (public.is_approver()) with check (public.is_approver());

-- Public bucket for finished images and videos. Instagram must be able to
-- download them from a public link, so do not put anything private here.
insert into storage.buckets (id, name, public) values ('media', 'media', true)
on conflict (id) do nothing;
