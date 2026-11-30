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
-- Team: owner and manager, activity log, phone alerts. Safe to run twice.
-- owner   = everything (Doc).
-- manager = reviews and approves posts, picks reel versions, TikTok, can PAUSE
--           posting in an emergency. Cannot change switches, settings, money,
--           Instagram logins or the team, cannot turn posting back on, and cannot
--           approve sponsored posts. The database enforces this, not just the hub.
alter table public.approvers add column if not exists role     text not null default 'owner';
alter table public.approvers add column if not exists name     text not null default '';
alter table public.approvers add column if not exists added_at timestamptz not null default now();
do $$ begin
  alter table public.approvers add constraint approvers_role_check check (role in ('owner', 'manager'));
exception when duplicate_object then null; end $$;

create or replace function public.is_approver() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.approvers where lower(email) = lower(auth.jwt() ->> 'email'))
$$;
create or replace function public.my_role() returns text
language sql stable security definer set search_path = public as $$
  select role from public.approvers where lower(email) = lower(auth.jwt() ->> 'email')
$$;
create or replace function public.is_owner() returns boolean
language sql stable security definer set search_path = public as $$
  select coalesce(public.my_role() = 'owner', false)
$$;
-- True for a person signed in to the hub (false for the pipeline's secret key).
create or replace function public.by_person() returns boolean
language sql stable set search_path = public as $$ select coalesce(auth.jwt() ->> 'role', '') = 'authenticated' $$;

-- Activity log: every choice made in the hub, plus what the pipeline did with it.
-- Nobody can edit or delete it from the hub; the owner sees everything, a manager his own.
create table if not exists public.activity_log (
  id       bigint generated always as identity primary key,
  at       timestamptz not null default now(),
  actor    text not null,                 -- email, or 'automatic' for the pipeline
  role     text not null default '',
  action   text not null,
  persona  text,
  post_id  uuid,
  item     text not null default '',
  result   text not null default '',
  detail   jsonb not null default '{}'
);
create index if not exists activity_log_at on public.activity_log (at desc);
alter table public.activity_log enable row level security;
drop policy if exists activity_read on public.activity_log;
create policy activity_read on public.activity_log for select to authenticated
  using (public.is_owner() or (public.is_approver() and lower(actor) = lower(auth.jwt() ->> 'email')));
revoke insert, update, delete on public.activity_log from anon, authenticated;

create or replace function public.write_log(p_action text, p_persona text, p_post uuid, p_item text, p_result text, p_detail jsonb)
returns void language plpgsql security definer set search_path = public as $$
begin
  insert into public.activity_log (actor, role, action, persona, post_id, item, result, detail)
  values (case when public.by_person() then coalesce(auth.jwt() ->> 'email', 'unknown') else 'automatic' end,
          case when public.by_person() then coalesce(public.my_role(), 'none') else 'pipeline' end,
          left(p_action, 120), p_persona, p_post, left(coalesce(p_item, ''), 200), left(coalesce(p_result, ''), 500), coalesce(p_detail, '{}'));
end $$;
revoke all on function public.write_log(text, text, uuid, text, text, jsonb) from public, anon, authenticated;

-- The hub records sign-ins and runs it starts here (always under the caller's own email).
create or replace function public.log_event(p_action text, p_persona text default null, p_item text default '', p_result text default '')
returns void language plpgsql security definer set search_path = public as $$
begin
  if not public.is_approver() then raise exception 'not allowed'; end if;
  perform public.write_log(p_action, p_persona, null, p_item, p_result, '{}');
end $$;

-- Posts: a manager may only review. Protected fields and sponsored approvals need the owner.
create or replace function public.posts_guard() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if not public.by_person() or public.is_owner() then return new; end if;
  if (new.persona, new.day, new.scheduled_at, new.format, new.platforms, new.hashtags, new.shots, new.sponsored, new.ig_media_id, new.ig_permalink)
     is distinct from (old.persona, old.day, old.scheduled_at, old.format, old.platforms, old.hashtags, old.shots, old.sponsored, old.ig_media_id, old.ig_permalink) then
    raise exception 'Only the owner can change that';
  end if;
  if new.status is distinct from old.status and new.status not in ('approved', 'rejected', 'planned', 'ready', 'generated') then
    raise exception 'Only the owner can do that';
  end if;
  if new.status = 'approved' and old.status is distinct from 'approved' and new.sponsored then
    raise exception 'Sponsored posts need the owner to approve them';
  end if;
  return new;
end $$;
drop trigger if exists posts_guard on public.posts;
create trigger posts_guard before update on public.posts for each row execute function public.posts_guard();

create or replace function public.posts_log() returns trigger
language plpgsql security definer set search_path = public as $$
declare it text := coalesce(nullif(new.title, ''), new.format); n int;
begin
  if public.by_person() then
    if new.status is distinct from old.status then
      if new.status = 'approved' and old.status = 'failed' then
        perform public.write_log('Asked to try posting again', new.persona, new.id, it, 'Tries again in the next hourly run', jsonb_build_object('scheduled_at', new.scheduled_at));
      elsif new.status = 'approved' then
        perform public.write_log('Approved', new.persona, new.id, it, 'Queued to post', jsonb_build_object('scheduled_at', new.scheduled_at));
      elsif new.status = 'rejected' then
        perform public.write_log('Rejected', new.persona, new.id, it, 'Will not be posted', '{}');
      elsif new.status = 'planned' then
        perform public.write_log('Asked for new images', new.persona, new.id, it, 'New images in the next image run', '{}');
      elsif new.status = 'generated' then
        perform public.write_log('Asked for new reel versions', new.persona, new.id, it, 'The laptop makes new versions (free)', '{}');
      elsif new.status = 'ready' and old.status = 'approved' then
        perform public.write_log('Moved back to review', new.persona, new.id, it, 'Not approved any more', '{}');
      else
        perform public.write_log('Changed status', new.persona, new.id, it, old.status || ' to ' || new.status, '{}');
      end if;
    end if;
    if new.caption is distinct from old.caption then
      perform public.write_log('Edited caption', new.persona, new.id, it, 'Caption saved', jsonb_build_object('before', old.caption, 'after', new.caption));
    end if;
    if (new.video ->> 'chosen') is distinct from (old.video ->> 'chosen') and new.video ->> 'chosen' is not null then
      select i into n from jsonb_array_elements_text(coalesce(new.video -> 'variants', '[]')) with ordinality as v(u, i) where u = new.video ->> 'chosen';
      perform public.write_log('Picked reel version', new.persona, new.id, it, 'Version ' || coalesce(n::text, '?'), jsonb_build_object('url', new.video ->> 'chosen'));
    end if;
    if new.platforms is distinct from old.platforms then
      perform public.write_log('Changed where it posts', new.persona, new.id, it, array_to_string(new.platforms, ', '), '{}');
    end if;
    if new.tiktok_done and not old.tiktok_done then
      perform public.write_log('Posted on TikTok', new.persona, new.id, it, 'Marked as posted', '{}');
    end if;
  elsif new.status is distinct from old.status and new.status in ('published', 'failed') then
    perform public.write_log(case when new.status = 'published' then 'Posted to Instagram' else 'Posting failed' end, new.persona, new.id, it,
      case when new.status = 'published' then coalesce(new.ig_permalink, 'Posted') else left(coalesce(new.error, 'Failed'), 300) end, '{}');
  end if;
  return null;
end $$;
drop trigger if exists posts_log on public.posts;
create trigger posts_log after update on public.posts for each row execute function public.posts_log();

-- Switches per model: everyone signed in can read; only the owner changes them.
drop policy if exists approver_personas on public.personas;
drop policy if exists team_read_personas on public.personas;
create policy team_read_personas on public.personas for select to authenticated using (public.is_approver());
drop policy if exists owner_write_personas on public.personas;
create policy owner_write_personas on public.personas for all to authenticated using (public.is_owner()) with check (public.is_owner());

create or replace function public.personas_log() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if not public.by_person() then return null; end if;
  if tg_op = 'INSERT' then perform public.write_log('Added model', new.id, null, new.name, 'Added', '{}'); return null; end if;
  if tg_op = 'DELETE' then perform public.write_log('Removed model', old.id, null, old.name, 'Removed', '{}'); return null; end if;
  if new.active is distinct from old.active then perform public.write_log('Model switch', new.id, null, new.name, 'Model ' || case when new.active then 'on' else 'off' end, '{}'); end if;
  if new.paused is distinct from old.paused then perform public.write_log('Posting switch', new.id, null, new.name, 'Posting ' || case when new.paused then 'paused' else 'on' end, '{}'); end if;
  if new.autopilot is distinct from old.autopilot then perform public.write_log('Autopilot switch', new.id, null, new.name, 'Autopilot ' || case when new.autopilot then 'on' else 'off' end, '{}'); end if;
  if new.min_qa_score is distinct from old.min_qa_score then perform public.write_log('Face match needed', new.id, null, new.name, old.min_qa_score || ' to ' || new.min_qa_score, '{}'); end if;
  if new.setup_done is distinct from old.setup_done then perform public.write_log('Setup checklist', new.id, null, new.name, 'Steps marked: ' || coalesce((select string_agg(k, ', ') from jsonb_each(new.setup_done) e(k, v) where v = 'true'), 'none'), '{}'); end if;
  return null;
end $$;
drop trigger if exists personas_log on public.personas;
create trigger personas_log after insert or update or delete on public.personas for each row execute function public.personas_log();

-- Shared settings (Pause everything, ...): read by everyone, changed by the owner.
drop policy if exists approver_settings on public.settings;
drop policy if exists team_read_settings on public.settings;
create policy team_read_settings on public.settings for select to authenticated using (public.is_approver());
drop policy if exists owner_write_settings on public.settings;
create policy owner_write_settings on public.settings for all to authenticated using (public.is_owner()) with check (public.is_owner());

create or replace function public.settings_log() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if not public.by_person() or (tg_op = 'UPDATE' and new.value is not distinct from old.value) then return null; end if;
  if new.key = 'paused' then
    perform public.write_log(case when new.value = 'true'::jsonb then 'Paused everything' else 'Turned posting back on' end, null, null, 'All models', case when new.value = 'true'::jsonb then 'Nothing posts' else 'Posting on' end, '{}');
  else
    perform public.write_log('Changed setting', null, null, new.key, new.value::text, '{}');
  end if;
  return null;
end $$;
drop trigger if exists settings_log on public.settings;
create trigger settings_log after insert or update on public.settings for each row execute function public.settings_log();

-- Emergency brake anyone on the team can pull. Turning posting back on stays with the owner.
create or replace function public.pause_posting(p_persona text default null)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not public.is_approver() then raise exception 'not allowed'; end if;
  if p_persona is null then
    insert into public.settings (key, value) values ('paused', 'true'::jsonb) on conflict (key) do update set value = 'true'::jsonb;
  else
    update public.personas set paused = true where id = p_persona;  -- logged by personas_log
  end if;
end $$;

-- Instagram logins: owner only.
create or replace function public.set_ig_login(p_persona text, p_user_id text, p_token text)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not public.is_owner() then raise exception 'not allowed'; end if;
  insert into public.persona_secrets (persona, ig_user_id, ig_token, updated_at)
  values (p_persona, nullif(trim(p_user_id), ''), nullif(trim(p_token), ''), now())
  on conflict (persona) do update set
    ig_user_id = coalesce(excluded.ig_user_id, persona_secrets.ig_user_id),
    ig_token   = coalesce(excluded.ig_token, persona_secrets.ig_token),
    updated_at = now();
  perform public.write_log('Saved Instagram login', p_persona, null, p_persona, 'Saved (token never shown)', '{}');
end $$;

-- Money: owner only. Follower counts: everyone reads, owner writes.
drop policy if exists approver_ledger on public.ledger;
drop policy if exists owner_ledger on public.ledger;
create policy owner_ledger on public.ledger for all to authenticated using (public.is_owner()) with check (public.is_owner());
drop policy if exists approver_account_stats on public.account_stats;
drop policy if exists team_read_account_stats on public.account_stats;
create policy team_read_account_stats on public.account_stats for select to authenticated using (public.is_approver());
drop policy if exists owner_write_account_stats on public.account_stats;
create policy owner_write_account_stats on public.account_stats for all to authenticated using (public.is_owner()) with check (public.is_owner());

create or replace function public.ledger_log() returns trigger
language plpgsql security definer set search_path = public as $$
declare r public.ledger;
begin
  if not public.by_person() then return null; end if;
  if tg_op = 'DELETE' then r := old; else r := new; end if;
  perform public.write_log(case when tg_op = 'DELETE' then 'Deleted ' else 'Added ' end || case when r.kind = 'revenue' then 'income' else 'expense' end,
    r.persona, null, r.vendor || coalesce(nullif(' · ' || r.description, ' · '), ''), '$' || r.amount_usd, '{}');
  return null;
end $$;
drop trigger if exists ledger_log on public.ledger;
create trigger ledger_log after insert or delete on public.ledger for each row execute function public.ledger_log();

-- The team list: the owner adds and removes people. There is always at least one owner.
drop policy if exists owner_approvers on public.approvers;
create policy owner_approvers on public.approvers for all to authenticated using (public.is_owner()) with check (public.is_owner());
create or replace function public.approvers_guard() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op in ('INSERT', 'UPDATE') then new.email := lower(trim(new.email)); end if;
  if tg_op in ('UPDATE', 'DELETE') and old.role = 'owner' and (tg_op = 'DELETE' or new.role <> 'owner')
     and (select count(*) from public.approvers where role = 'owner') <= 1 then
    raise exception 'Keep at least one owner';
  end if;
  return case when tg_op = 'DELETE' then old else new end;
end $$;
drop trigger if exists approvers_guard on public.approvers;
create trigger approvers_guard before insert or update or delete on public.approvers for each row execute function public.approvers_guard();
create or replace function public.approvers_log() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if not public.by_person() then return null; end if;
  if tg_op = 'INSERT' then perform public.write_log('Added to team', null, null, new.email, 'Role: ' || new.role, '{}');
  elsif tg_op = 'DELETE' then perform public.write_log('Removed from team', null, null, old.email, 'Access removed', '{}');
  elsif new.role is distinct from old.role then perform public.write_log('Changed role', null, null, new.email, old.role || ' to ' || new.role, '{}');
  end if;
  return null;
end $$;
drop trigger if exists approvers_log on public.approvers;
create trigger approvers_log after insert or update or delete on public.approvers for each row execute function public.approvers_log();

-- Phone alerts (free web push). The hourly run sends them; its keys live in app_secrets,
-- which only the pipeline can read. Each phone or computer that turns alerts on is a row here.
create table if not exists public.app_secrets (key text primary key, value text not null);
alter table public.app_secrets enable row level security;  -- no policies: pipeline only
create table if not exists public.push_devices (
  endpoint    text primary key,
  p256dh      text not null,
  auth        text not null,
  email       text not null,
  tz          text not null default 'UTC',
  created_at  timestamptz not null default now(),
  last_sent   timestamptz
);
create table if not exists public.push_sent (
  endpoint  text not null references public.push_devices(endpoint) on delete cascade,
  key       text not null,
  sent_at   timestamptz not null default now(),
  primary key (endpoint, key)
);
alter table public.push_devices enable row level security;  -- written through the functions below
alter table public.push_sent    enable row level security;

create or replace function public.push_public_key() returns text
language sql stable security definer set search_path = public as $$
  select value from public.app_secrets where key = 'vapid_public' and public.is_approver()
$$;
create or replace function public.save_push_device(p_endpoint text, p_p256dh text, p_auth text, p_tz text)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not public.is_approver() then raise exception 'not allowed'; end if;
  insert into public.push_devices (endpoint, p256dh, auth, email, tz)
  values (p_endpoint, p_p256dh, p_auth, lower(auth.jwt() ->> 'email'), coalesce(nullif(p_tz, ''), 'UTC'))
  on conflict (endpoint) do update set p256dh = excluded.p256dh, auth = excluded.auth, email = excluded.email, tz = excluded.tz;
  perform public.write_log('Turned on phone alerts', null, null, left(p_tz, 60), 'Alerts on for this device', '{}');
end $$;
create or replace function public.remove_push_device(p_endpoint text)
returns void language plpgsql security definer set search_path = public as $$
begin
  delete from public.push_devices where endpoint = p_endpoint and email = lower(auth.jwt() ->> 'email');
end $$;

revoke all on function public.my_role() from public, anon;
revoke all on function public.is_owner() from public, anon;
revoke all on function public.log_event(text, text, text, text) from public, anon;
revoke all on function public.pause_posting(text) from public, anon;
revoke all on function public.push_public_key() from public, anon;
revoke all on function public.save_push_device(text, text, text, text) from public, anon;
revoke all on function public.remove_push_device(text) from public, anon;
grant execute on function public.my_role() to authenticated;
grant execute on function public.is_owner() to authenticated;
grant execute on function public.log_event(text, text, text, text) to authenticated;
grant execute on function public.pause_posting(text) to authenticated;
grant execute on function public.push_public_key() to authenticated;
grant execute on function public.save_push_device(text, text, text, text) to authenticated;
grant execute on function public.remove_push_device(text) to authenticated;

-- Laptop Reel Maker uploads with the owner's login only.
drop policy if exists approver_media_insert on storage.objects;
create policy approver_media_insert on storage.objects for insert to authenticated
  with check (bucket_id = 'media' and public.is_owner());
drop policy if exists approver_media_update on storage.objects;
create policy approver_media_update on storage.objects for update to authenticated
  using (bucket_id = 'media' and public.is_owner()) with check (bucket_id = 'media' and public.is_owner());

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
