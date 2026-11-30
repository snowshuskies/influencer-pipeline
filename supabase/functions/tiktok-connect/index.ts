// Finishes "Connect TikTok" from the Model Hub. The hub sends the one-time code TikTok gave it;
// this swaps it for her tokens using the app's client secret (which the hub never sees) and saves
// them where only the pipeline can read them. Only signed-in hub approvers may call it.
const URL_ = Deno.env.get("SUPABASE_URL")!;
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const ANON = Deno.env.get("SUPABASE_ANON_KEY")!;
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const out = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...CORS, "Content-Type": "application/json" } });
const svc = (path: string, init: RequestInit = {}) =>
  fetch(`${URL_}/rest/v1/${path}`, {
    ...init,
    headers: { apikey: SERVICE, Authorization: `Bearer ${SERVICE}`, "Content-Type": "application/json", ...(init.headers || {}) },
  });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return out("ok");
  if (req.method !== "POST") return out({ error: "POST only" }, 405);
  try {
    // 1. Who is asking? Must be signed in to the hub and on the approvers list.
    const auth = req.headers.get("Authorization") || "";
    const u = await fetch(`${URL_}/auth/v1/user`, { headers: { apikey: req.headers.get("apikey") || ANON, Authorization: auth } });
    if (!u.ok) return out({ error: "Sign in to the hub first" }, 401);
    const email = (await u.json()).email || "";
    const ap = await (await svc(`approvers?select=email&email=eq.${encodeURIComponent(email)}`)).json();
    if (!email || !Array.isArray(ap) || !ap.length) return out({ error: "Not allowed" }, 403);

    const { persona, code, redirect_uri } = await req.json();
    if (!/^[a-z][a-z0-9_-]{1,30}$/.test(persona || "") || !code || !redirect_uri) return out({ error: "Bad request" }, 400);
    const known = await (await svc(`personas?select=id&id=eq.${persona}`)).json();
    if (!Array.isArray(known) || !known.length) return out({ error: "Unknown model" }, 400);

    // 2. The app keys saved in the hub (Run > TikTok app).
    const key = (await (await svc("settings?select=value&key=eq.tiktok_client_key")).json())[0]?.value;
    const secret = (await (await svc("app_secrets?select=value&key=eq.tiktok_client_secret")).json())[0]?.value;
    if (!key || !secret) return out({ error: "Save the TikTok app keys first (Run tab)" }, 400);

    // 3. Swap the code for her tokens.
    const t = await fetch("https://open.tiktokapis.com/v2/oauth/token/", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_key: key, client_secret: secret, code, grant_type: "authorization_code", redirect_uri }),
    });
    const tj = await t.json();
    if (!tj.access_token) return out({ error: tj.error_description || tj.error || "TikTok refused the code" }, 400);
    const exp = (s: number) => new Date(Date.now() + (s || 0) * 1000).toISOString();
    const row = {
      persona, tt_open_id: tj.open_id, tt_access_token: tj.access_token, tt_access_expires: exp(tj.expires_in),
      tt_refresh_token: tj.refresh_token, tt_refresh_expires: exp(tj.refresh_expires_in), tt_scope: tj.scope, updated_at: new Date().toISOString(),
    };
    const s = await svc("persona_secrets?on_conflict=persona", {
      method: "POST", headers: { Prefer: "resolution=merge-duplicates,return=minimal" }, body: JSON.stringify([row]),
    });
    if (!s.ok) return out({ error: "Could not save: " + (await s.text()).slice(0, 200) }, 500);

    // 4. Her TikTok name and posting options, for the Review tab (best effort).
    let username = null;
    try {
      const ci = await (await fetch("https://open.tiktokapis.com/v2/post/publish/creator_info/query/", {
        method: "POST", headers: { Authorization: `Bearer ${tj.access_token}`, "Content-Type": "application/json; charset=UTF-8" }, body: "{}",
      })).json();
      const d = ci.data || {};
      username = d.creator_username || null;
      if (d.privacy_level_options) {
        await svc(`personas?id=eq.${persona}`, {
          method: "PATCH", headers: { Prefer: "return=minimal" },
          body: JSON.stringify({ tiktok_info: {
            nickname: d.creator_nickname, username, avatar: d.creator_avatar_url, privacy_options: d.privacy_level_options,
            comment_disabled: !!d.comment_disabled, duet_disabled: !!d.duet_disabled, stitch_disabled: !!d.stitch_disabled,
            max_video_sec: d.max_video_post_duration_sec, checked_at: new Date().toISOString() } }),
        });
      }
    } catch (_) { /* the daily run fills this in */ }
    return out({ ok: true, username, scope: tj.scope });
  } catch (e) {
    return out({ error: String(e).slice(0, 200) }, 500);
  }
});
