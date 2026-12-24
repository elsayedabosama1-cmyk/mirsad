var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// worker.js
var __defProp2 = Object.defineProperty;
var __name2 = /* @__PURE__ */ __name((target, value) => __defProp2(target, "name", { value, configurable: true }), "__name");
var REPO = "elsayedabosama1-cmyk/mirsad";
var BR = "main";
var WFS = [
  { file: "import-news.yml", fromHour: 0, toHour: 23 },
  { file: "gold.yml", fromHour: 7, toHour: 19 },
  // قراءات الأسعار: الموقع بيقرا data/gold-readings.json، فلو الملف ما اتولّدش الأسعار بتقدم.
  // جدولة GitHub للـworkflow ده بتتخنق (٤ مرات في اليوم بدل ٩٦)، فالكرون الموثوق بيشغّله هنا.
  { file: "gold-readings.yml", fromHour: 0, toHour: 23 },
  // ريل الذهب: ٧:٣٠ UTC = ٩:٣٠ القاهرة، مرة واحدة في اليوم.
  { file: "gold-reel.yml", fromHour: 7, toHour: 7, atMinute: 30, oncePerDay: true }
];
var LAST = null;
var json = /* @__PURE__ */ __name2((o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } }), "json");
async function gh(env, method, path, body) {
  return fetch("https://api.github.com/repos/" + REPO + path, {
    method,
    headers: { Authorization: "Bearer " + env.GITHUB_TOKEN, Accept: "application/vnd.github+json", "User-Agent": "mirsad-cron", "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : void 0
  });
}
__name(gh, "gh");
__name2(gh, "gh");
async function latestRun(env, wf) {
  const r = await gh(env, "GET", "/actions/workflows/" + wf + "/runs?per_page=1");
  if (r.status !== 200)
    return null;
  try {
    const j = await r.json();
    return Array.isArray(j.workflow_runs) && j.workflow_runs.length ? j.workflow_runs[0] : null;
  } catch (e) {
    return null;
  }
}
__name(latestRun, "latestRun");
__name2(latestRun, "latestRun");
async function busyRun(env, wf) {
  for (const st of ["in_progress", "queued", "waiting"]) {
    const r = await gh(env, "GET", "/actions/workflows/" + wf + "/runs?per_page=10&status=" + st);
    if (r.status !== 200)
      return { unknown: true, state: st };
    try {
      const j = await r.json();
      if (Array.isArray(j.workflow_runs) && j.workflow_runs.length)
        return { run: j.workflow_runs[0], state: st };
    } catch (e) {
      return { unknown: true, state: st };
    }
  }
  return null;
}
__name(busyRun, "busyRun");
__name2(busyRun, "busyRun");
async function tickOne(env, wf, now) {
  const h = now.getUTCHours();
  if (h < wf.fromHour || h > wf.toHour)
    return { file: wf.file, skipped: "outside_window" };
  if (wf.atMinute !== void 0) {
    const m = now.getUTCMinutes();
    if (m < wf.atMinute || m >= wf.atMinute + 10)
      return { file: wf.file, skipped: "not_slot" };
  }
  if (wf.oncePerDay) {
    const last = await latestRun(env, wf.file);
    if (last && last.created_at && String(last.created_at).slice(0, 10) === now.toISOString().slice(0, 10)) {
      return { file: wf.file, skipped: "already_ran_today", run: last.id };
    }
  }
  const busy = await busyRun(env, wf.file);
  if (busy && busy.unknown)
    return { file: wf.file, ok: false, why: "runs-unreadable", state: busy.state };
  if (busy && busy.run)
    return { file: wf.file, skipped: "busy", run: busy.run.id, state: busy.state };
  const r = await gh(env, "POST", "/actions/workflows/" + wf.file + "/dispatches", { ref: BR });
  return { file: wf.file, ok: r.status === 204, status: r.status };
}
__name(tickOne, "tickOne");
__name2(tickOne, "tickOne");
async function tick(env, now = /* @__PURE__ */ new Date()) {
  if (!env.GITHUB_TOKEN)
    return LAST = { at: now.toISOString(), ok: false, why: "no-token" };
  const results = [];
  for (const wf of WFS) {
    try {
      results.push(await tickOne(env, wf, now));
    } catch (e) {
      results.push({ file: wf.file, ok: false, why: String(e && e.message || e).slice(0, 120) });
    }
  }
  const ok = results.every((x) => x.ok !== false);
  return LAST = { at: now.toISOString(), ok, results };
}
__name(tick, "tick");
__name2(tick, "tick");
var READINGS_PATH = "/v1/readings/collect";
var READINGS_PUBLIC = "https://mirsad-readings.elsayedabosama1.workers.dev" + READINGS_PATH;
async function collectReadings(env) {
  if (!env.READINGS_TOKEN)
    return { ok: false, why: "no-readings-token" };
  var init = { method: "POST", headers: { authorization: "Bearer " + env.READINGS_TOKEN, "user-agent": "mirsad-cron" } };
  try {
    var r;
    if (env.READINGS) {
      r = await env.READINGS.fetch("https://readings.internal" + READINGS_PATH, init);
    } else {
      r = await fetch(READINGS_PUBLIC, init);
    }
    var body = null;
    try {
      body = await r.json();
    } catch (e) {
      body = null;
    }
    return { ok: r.ok, status: r.status, via: env.READINGS ? "binding" : "public", stored: body && body.stored, errors: body && body.errors };
  } catch (e) {
    return { ok: false, via: env.READINGS ? "binding" : "public", why: String(e && e.message || e).slice(0, 120) };
  }
}
__name(collectReadings, "collectReadings");
__name2(collectReadings, "collectReadings");
var worker_default = {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(env).catch(() => {
    }));
    ctx.waitUntil(collectReadings(env).then((r) => {
      LAST = Object.assign({}, LAST || {}, { readings: r, readings_at: (/* @__PURE__ */ new Date()).toISOString() });
      console.log("readings: " + JSON.stringify(r));
    }).catch((e) => {
      console.log("readings failed: " + String(e && e.message || e));
    }));
  },
  async fetch(req, env) {
    const p = new URL(req.url).pathname;
    if (p === "/status" || p === "/")
      return json({ ok: true, app: "mirsad-cron", workflows: WFS.map((w) => w.file), last: LAST });
    return json({ ok: false, error: "not_found" }, 404);
  }
};
export {
  WFS,
  worker_default as default,
  tick,
  tickOne
};
