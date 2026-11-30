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

-- ---------------------------------------------------------------------------
-- Several models. One row per model; the hub and the pipeline read each
-- model's own switches from here. Instagram logins live in persona_secrets,
-- which the hub can write but never read back.
create table if not exists public.personas (
  id            text primary key,              -- matches persona/<id>.yaml
  name          text not null,
  active        boolean not null default true,  -- false = skipped by every run
  paused        boolean not null default false,
  autopilot     boolean not null default false,
  min_qa_score  int not null default 8,
  setup_done    jsonb not null default '{}',
  created_at    timestamptz not null default now()
);
insert into public.personas (id, name, paused, autopilot, min_qa_score)
select 'mara', 'Mara',
  coalesce((select (value)::text::boolean from public.settings where key = 'paused'), false),
  coalesce((select (value)::text::boolean from public.settings where key = 'autopilot'), false),
  coalesce((select (value)::text::int from public.settings where key = 'min_qa_score'), 8)
on conflict (id) do nothing;

create table if not exists public.persona_secrets (
  persona     text primary key references public.personas(id) on delete cascade,
  ig_user_id  text,
  ig_token    text,
  updated_at  timestamptz not null default now()
);

alter table public.personas        enable row level security;
alter table public.persona_secrets enable row level security;  -- no policies: only the pipeline's secret key reads it

drop policy if exists approver_personas on public.personas;
create policy approver_personas on public.personas for all to authenticated
  using (public.is_approver()) with check (public.is_approver());

-- The hub saves an Instagram login through this; it can never read one back.
create or replace function public.set_ig_login(p_persona text, p_user_id text, p_token text)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not public.is_approver() then raise exception 'not allowed'; end if;
  insert into public.persona_secrets (persona, ig_user_id, ig_token, updated_at)
  values (p_persona, nullif(trim(p_user_id), ''), nullif(trim(p_token), ''), now())
  on conflict (persona) do update set
    ig_user_id = coalesce(excluded.ig_user_id, persona_secrets.ig_user_id),
    ig_token   = coalesce(excluded.ig_token, persona_secrets.ig_token),
    updated_at = now();
end $$;

-- Which models have an Instagram login saved (yes/no only).
create or replace function public.ig_logins()
returns table (persona text, connected boolean, updated_at timestamptz)
language sql stable security definer set search_path = public as $$
  select s.persona, (s.ig_user_id is not null and s.ig_token is not null), s.updated_at
  from public.persona_secrets s where public.is_approver()
$$;
revoke all on function public.set_ig_login(text, text, text) from public, anon;
revoke all on function public.ig_logins() from public, anon;
grant execute on function public.set_ig_login(text, text, text) to authenticated;
grant execute on function public.ig_logins() to authenticated;
create index if not exists posts_persona_idx on public.posts (persona, status, scheduled_at);

-- ---------------------------------------------------------------------------
-- Money and growth (Money tab in the hub). Safe to run twice.
-- ledger: expenses and income you enter by hand (bills, subscriptions, affiliate
-- payouts, sponsored posts). AI calls the pipeline makes are logged separately in
-- persona/<id>/costs.jsonl; the hub adds both together and exports them as CSV.
create table if not exists public.ledger (
  id           uuid primary key default gen_random_uuid(),
  entry_date   date not null default current_date,
  persona      text,                                     -- null = shared by every model
  kind         text not null check (kind in ('expense', 'revenue')),
  vendor       text not null default '',                 -- who was paid, or who paid you
  category     text not null default '',
  description  text not null default '',
  amount_usd   numeric(12,2) not null check (amount_usd >= 0),
  actual_bill  boolean not null default false,           -- the real monthly bill: replaces the pipeline's estimates for that vendor and month
  created_at   timestamptz not null default now()
);
create index if not exists ledger_date on public.ledger (entry_date);

-- Followers per model per day: the daily stats run saves it; the hub can add one by hand.
create table if not exists public.account_stats (
  persona    text not null,
  taken_on   date not null default current_date,
  followers  int not null check (followers >= 0),
  primary key (persona, taken_on)
);

alter table public.ledger        enable row level security;
alter table public.account_stats enable row level security;
drop policy if exists approver_ledger on public.ledger;
create policy approver_ledger on public.ledger for all to authenticated
  using (public.is_approver()) with check (public.is_approver());
drop policy if exists approver_account_stats on public.account_stats;
create policy approver_account_stats on public.account_stats for all to authenticated
  using (public.is_approver()) with check (public.is_approver());

-- Laptop Reel Maker (tools/reelmaker): signs in with an approver's hub login and uploads
-- the photo reels it makes to the public media bucket (upsert needs select, insert, update).
drop policy if exists approver_media_select on storage.objects;
create policy approver_media_select on storage.objects for select to authenticated
  using (bucket_id = 'media' and public.is_approver());
drop policy if exists approver_media_insert on storage.objects;
create policy approver_media_insert on storage.objects for insert to authenticated
  with check (bucket_id = 'media' and public.is_approver());
drop policy if exists approver_media_update on storage.objects;
create policy approver_media_update on storage.objects for update to authenticated
  using (bucket_id = 'media' and public.is_approver()) with check (bucket_id = 'media' and public.is_approver());

-- ---------------------------------------------------------------------------
-- TikTok (official Content Posting API). Safe to run twice.
-- Each model chooses how her TikTok gets posts:
--   manual = download in the hub and post in the TikTok app (no API)
--   drafts = the pipeline sends the post to her TikTok inbox; you finish it in the app
--   direct = the pipeline posts it (only after TikTok approves the app in its audit)
alter table public.personas add column if not exists tiktok_mode text not null default 'manual';
alter table public.personas drop constraint if exists personas_tiktok_mode_check;
alter table public.personas add constraint personas_tiktok_mode_check check (tiktok_mode in ('manual','drafts','direct'));
-- Her TikTok name, privacy choices and limits, refreshed by the pipeline (no secrets in here).
alter table public.personas add column if not exists tiktok_info jsonb;

alter table public.persona_secrets add column if not exists tt_open_id         text;
alter table public.persona_secrets add column if not exists tt_access_token    text;
alter table public.persona_secrets add column if not exists tt_access_expires  timestamptz;
alter table public.persona_secrets add column if not exists tt_refresh_token   text;
alter table public.persona_secrets add column if not exists tt_refresh_expires timestamptz;
alter table public.persona_secrets add column if not exists tt_scope           text;

alter table public.posts add column if not exists tt_publish_id text;   -- TikTok's id for the send
alter table public.posts add column if not exists tt_status     text;   -- sending, in_drafts, posted, failed
alter table public.posts add column if not exists tt_post_id    text;
alter table public.posts add column if not exists tt_opts       jsonb;  -- {privacy, comment, duet, stitch, your_brand, branded}

-- Keys only the pipeline and the TikTok connect function can read (no policies = no hub access).
create table if not exists public.app_secrets (key text primary key, value text not null);
alter table public.app_secrets enable row level security;

-- Save the TikTok app keys from the hub. The client key is public (it is in the sign-in link);
-- the client secret goes where the hub can never read it back. Owner only once roles exist.
create or replace function public.set_tiktok_app(p_client_key text, p_client_secret text)
returns void language plpgsql security definer set search_path = public as $$
declare ok boolean;
begin
  if to_regprocedure('public.is_owner()') is not null then execute 'select public.is_owner()' into ok;
  else ok := public.is_approver(); end if;
  if not coalesce(ok, false) then raise exception 'not allowed'; end if;
  if nullif(trim(p_client_key), '') is not null then
    insert into public.settings (key, value) values ('tiktok_client_key', to_jsonb(trim(p_client_key)))
    on conflict (key) do update set value = excluded.value;
  end if;
  if nullif(trim(p_client_secret), '') is not null then
    insert into public.app_secrets (key, value) values ('tiktok_client_secret', trim(p_client_secret))
    on conflict (key) do update set value = excluded.value;
  end if;
end $$;

-- Is the TikTok app set up? (yes/no only, never the secret)
create or replace function public.tiktok_app_ready()
returns boolean language sql stable security definer set search_path = public as $$
  select public.is_approver() and exists (select 1 from public.app_secrets where key = 'tiktok_client_secret')
$$;

-- Which models have TikTok connected, and until when the connection lasts (yes/no only).
create or replace function public.tiktok_logins()
returns table (persona text, connected boolean, expires timestamptz, scope text)
language sql stable security definer set search_path = public as $$
  select s.persona, (s.tt_refresh_token is not null), s.tt_refresh_expires, s.tt_scope
  from public.persona_secrets s where public.is_approver()
$$;
revoke all on function public.set_tiktok_app(text, text) from public, anon;
revoke all on function public.tiktok_app_ready() from public, anon;
revoke all on function public.tiktok_logins() from public, anon;
grant execute on function public.set_tiktok_app(text, text) to authenticated;
grant execute on function public.tiktok_app_ready() to authenticated;
grant execute on function public.tiktok_logins() to authenticated;
