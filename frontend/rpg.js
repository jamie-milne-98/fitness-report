/* Life RPG layer: Command Deck and Certifications pages.

   Game model ported from gamify (https://github.com/defmylife/gamify, MIT): levels and titles, an XP ledger,
   a main quest line that unlocks chapter by chapter, weekly missions with a bonus chest, streaks, and hidden
   achievements that reveal themselves when earned.

   XP sources:
   - fitness: daily directives and weekly missions, worked out at build time by backend/rpg.py (report.rpg)
   - certifications: revision minutes and passed exams, logged here and stored via /api/rpg
   - main quests and achievements: unlocked here from both of the above */
window.RPG = (function () {
  const REVISION_DAILY_CAP = 240;  // XP per day from revision (1 XP per minute)
  const CERT_PASS_XP = 1000;
  const PLACEHOLDERS = [
    { id: "aws-ccp", name: "AWS Certified Cloud Practitioner", provider: "Amazon Web Services", goal_hours: 30 },
    { id: "az-900", name: "Microsoft Azure Fundamentals (AZ-900)", provider: "Microsoft", goal_hours: 20 },
    { id: "comptia-sec-plus", name: "CompTIA Security+", provider: "CompTIA", goal_hours: 60 },
  ].map((c) => ({ ...c, status: "planned", target_date: null, passed_on: null, notes: "", placeholder: true }));

  const MAIN_QUESTS = [
    { id: "MQ-1", name: "Launch Sequence", xp: 100, desc: "Log a run, a gym session and a day of food.", need: ["first_run", "first_gym", "first_fuel"] },
    { id: "MQ-2", name: "Protein Orbit", xp: 200, desc: "Hit your protein target 7 days in a row.", need: ["protein_7"] },
    { id: "MQ-3", name: "Fuel Discipline", xp: 300, desc: "Stay under your calorie target on 5 days in one week.", need: ["cal_week"] },
    { id: "MQ-4", name: "Deep Space Run", xp: 400, desc: "Run 10 km in one go.", need: ["run_10k"] },
    { id: "MQ-5", name: "Hyperdrive", xp: 500, desc: "Complete the weekly km mission 4 weeks in a row.", need: ["km_4_weeks"] },
    { id: "MQ-6", name: "Iron Constellation", xp: 600, desc: "Complete 50 gym sessions.", need: ["gym_50"] },
    { id: "MQ-7", name: "Scholar of the Stars", xp: 800, desc: "Pass your first certification.", need: ["first_cert"] },
    { id: "MQ-8", name: "Sovereign of the System", xp: 1000, desc: "Hold a 30-day activity streak.", need: ["streak_30"] },
  ];

  // Hidden until earned (gamify style): only the hint shows while locked.
  const ACHIEVEMENTS = [
    { id: "first_run", glyph: "☄", name: "First Light", xp: 50, hint: "Every voyage starts with one stride." },
    { id: "gym_10", glyph: "⛭", name: "Iron Initiate", xp: 75, hint: "Return to the forge, again and again." },
    { id: "run_10k", glyph: "◉", name: "Event Horizon", xp: 100, hint: "A distance with a round number." },
    { id: "run_half", glyph: "◐", name: "Half-Light Speed", xp: 200, hint: "Halfway to legend." },
    { id: "run_marathon", glyph: "✪", name: "Marathon Nebula", xp: 500, hint: "The longest classic distance." },
    { id: "km_100", glyph: "◌", name: "Century Orbit", xp: 100, hint: "The kilometres add up." },
    { id: "km_500", glyph: "⊛", name: "Asteroid Belt", xp: 250, hint: "Keep adding them up." },
    { id: "km_1000", glyph: "✺", name: "Light-Year Legs", xp: 500, hint: "A four-digit odometer." },
    { id: "gym_100", glyph: "⚒", name: "Forged in Iron", xp: 300, hint: "A three-digit forge count." },
    { id: "sets_1000", glyph: "✹", name: "Thousand Suns", xp: 200, hint: "Count every working set." },
    { id: "protein_14", glyph: "⬢", name: "Protein Pulsar", xp: 150, hint: "Fuel without a gap, twice as long." },
    { id: "perfect_week", glyph: "✸", name: "Supernova Week", xp: 200, hint: "Leave no mission undone." },
    { id: "steps_20k", glyph: "☾", name: "Moonwalker", xp: 50, hint: "A very long walk." },
    { id: "streak_7", glyph: "➶", name: "Steady Thrusters", xp: 75, hint: "Show up, day after day." },
    { id: "streak_30", glyph: "∞", name: "Unbroken Orbit", xp: 300, hint: "A month without missing a beat." },
    { id: "first_revision", glyph: "⌁", name: "Signal Received", xp: 25, hint: "Open the books." },
    { id: "revision_10h", glyph: "⌬", name: "Data Miner", xp: 100, hint: "Hours in the archive." },
    { id: "revision_50h", glyph: "⎔", name: "Archive Keeper", xp: 300, hint: "Many more hours in the archive." },
    { id: "first_cert", glyph: "✦", name: "Certified Pilot", xp: 250, hint: "Prove it under exam conditions." },
    { id: "certs_3", glyph: "❂", name: "Constellation of Credentials", xp: 500, hint: "Three proofs, one sky." },
    { id: "campaign_won", glyph: "⚑", name: "Season Champion", xp: 300, hint: "See a whole season through." },
  ];

  // Wish-list rewards: one wished-for item per milestone level, matched by price band. Levels ending in 0 get
  // bigger treats than the 5s around them; 10, 25, 50 and 100 are landmark levels with the biggest ones.
  // The bands can be edited on the Rewards page (stored as player.reward_bands).
  const LANDMARKS = new Set([10, 25, 50, 100]);
  const DEFAULT_BANDS = [[5, 0, 15], [10, 30, 50], [15, 10, 20], [20, 40, 60], [25, 75, 100], [30, 50, 75], [35, 20, 30],
    [40, 60, 90], [45, 25, 40], [50, 150, 250], [55, 30, 45], [60, 90, 120], [65, 35, 50], [70, 100, 150], [75, 40, 60],
    [80, 120, 180], [85, 45, 70], [90, 150, 200], [95, 50, 80], [100, 300, 500]].map(([level, min, max]) => ({ level, min, max }));
  const money = (v) => "£" + (Number.isInteger(+v) ? (+v).toLocaleString() : (+v).toFixed(2));

  let ctx = null;     // helpers from app.js
  let player = null;  // { profile, certs, revision }
  let ui = { open: null, edit: null, editCallsign: false, editWish: null };

  const store = {
    get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
  };
  const blank = () => ({ version: 1, profile: { callsign: "Commander", class: "" }, certs: PLACEHOLDERS.map((c) => ({ ...c })), revision: [], wishlist: [], reward_bands: null, campaigns: [] });

  // ---------- storage ----------
  async function load(c) {
    ctx = c;
    if (ctx.mode === "static") player = store.get("fr.rpg") || blank();
    else {
      try {
        const r = await fetch("/api/rpg");
        player = (r.ok && (await r.json())) || blank();
      } catch { player = store.get("fr.rpg.cache") || blank(); }
    }
    player.wishlist = player.wishlist || [];  // older saves have no wish list yet
    player.campaigns = player.campaigns || [];
  }

  const bands = () => [...(player.reward_bands || DEFAULT_BANDS)].sort((a, b) => a.level - b.level);

  // Earliest-added wish takes the first free milestone whose price band covers it.
  function rewardTrack(levels, current) {
    const taken = new Map(), waiting = [];
    const B = bands();
    const wishes = [...player.wishlist].sort((a, b) => (a.added_on < b.added_on ? -1 : a.added_on > b.added_on ? 1 : String(a.id).localeCompare(String(b.id))));
    for (const w of wishes) {
      const b = B.find((x) => !taken.has(x.level) && w.price >= x.min && w.price <= x.max);
      if (b) taken.set(b.level, w); else waiting.push(w);
    }
    const xpOf = (lv) => (levels.find((x) => x.level === lv) || {}).xp;
    const track = B.map((b) => ({ ...b, landmark: LANDMARKS.has(b.level), big: b.level % 10 === 0, item: taken.get(b.level) || null,
                                  xp: xpOf(b.level), unlocked: current >= b.level }));
    return { track, waiting, levelOf: Object.fromEntries([...taken].map(([lv, w]) => [w.id, lv])) };
  }

  async function save() {
    if (ctx.mode === "static") { store.set("fr.rpg", player); return true; }
    try {
      const r = await fetch("/api/rpg", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(player) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.status);
      player = await r.json();
      store.set("fr.rpg.cache", player);
      return true;
    } catch (e) { ctx.banner("Could not save: " + ctx.esc(e.message)); return false; }
  }

  // ---------- game state ----------
  const addDays = (iso, n) => { const d = new Date(iso + "T12:00:00"); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
  const minDate = (a, b) => (!a ? b : !b ? a : a < b ? a : b);

  // ---------- seasonal campaigns ----------
  // A 6-8 week arc ending on a race or exam date, with quests generated for it and scored from your data,
  // plus any custom quests you add. Finishing every quest wins the campaign (+CAMPAIGN_WIN_XP).
  const CAMPAIGN_WIN_XP = 500;
  const RACES = [["5K", 5], ["10K", 10], ["Half marathon", 21.1], ["Marathon", 42.2]];
  const dayRange = (a, b) => { const out = []; for (let d = a; d <= b; d = addDays(d, 1)) out.push(d); return out; };

  function campaignState(c, R, D) {
    const today = ctx.todayISO();
    const start = c.start_date, end = c.target_date;
    const weeks = Math.max(1, Math.round((new Date(end + "T12:00:00") - new Date(start + "T12:00:00")) / 604800000));
    const days = dayRange(start, minDate(end, today));
    const daily = Object.fromEntries((D.daily || []).map((d) => [d.date, d]));
    const awards = (d) => new Set((R.days[d] || []).map((a) => a[0]));
    const runs = (D.runs || []).filter((r) => r.date >= start && r.date <= end);
    // first day a running total reaches the target
    const cumulative = (valueOf, target) => {
      let tot = 0, doneOn = null;
      for (const d of days) { tot += valueOf(d) || 0; if (!doneOn && tot >= target) doneOn = d; }
      return { progress: tot, target, doneOn };
    };
    const q = [];
    if (c.kind === "race") {
      const km = c.distance_km, wk = R.config.weekly_km;
      const longKm = Math.round((km >= 21 ? Math.min(km * 0.75, 32) : Math.max(km * 1.2, 6)) * 10) / 10;
      q.push({ id: "volume", label: `Build the engine: run ${Math.round(weeks * wk)} km`, xp: 200, unit: "km", ...cumulative((d) => (daily[d] || {}).run_km, Math.round(weeks * wk)) });
      const long = [...runs].sort((a, b) => (a.date < b.date ? -1 : 1)).find((r) => r.km >= longKm && r.date < end);
      q.push({ id: "long", label: `Long-range probe: one run of ${longKm} km`, xp: 200, unit: "km",
               progress: Math.max(0, ...runs.filter((r) => r.date < end).map((r) => r.km)), target: longKm, doneOn: long ? long.date : null });
      // three runs a week in all but two of the weeks
      let good = 0, doneOn = null;
      for (let w = 0; w < weeks; w++) {
        const ws = addDays(start, w * 7), we = addDays(ws, 6);
        if (we > today && we > end) break;
        if (runs.filter((r) => r.date >= ws && r.date <= we && r.km >= 0.5).length >= 3) { good++; if (!doneOn && good >= Math.max(1, weeks - 2)) doneOn = minDate(we, end); }
      }
      q.push({ id: "cadence", label: `Steady cadence: 3 runs a week in ${Math.max(1, weeks - 2)} weeks`, xp: 200, unit: "weeks", progress: good, target: Math.max(1, weeks - 2), doneOn });
      q.push({ id: "strength", label: `Hull reinforcement: ${weeks} gym sessions`, xp: 150, unit: "sessions", ...cumulative((d) => (daily[d] || {}).gym_sessions, weeks) });
      const need = Math.ceil(0.6 * weeks * 7);
      q.push({ id: "fuel", label: `Fuel the build: protein target on ${need} days`, xp: 150, unit: "days", ...cumulative((d) => awards(d).has("protein") ? 1 : 0, need) });
      // taper: the last 7 days before race day hold at most 70% of the earlier average week
      const taperStart = addDays(end, -7), taperEnd = addDays(end, -1);
      const sumKm = (a, b) => dayRange(a, b).reduce((s, d) => s + ((daily[d] || {}).run_km || 0), 0);
      const preEnd = minDate(addDays(taperStart, -1), today), preDays = preEnd >= start ? dayRange(start, preEnd).length : 0;
      const avgWeek = preDays >= 7 ? sumKm(start, preEnd) / (preDays / 7) : 0;
      const taperKm = sumKm(taperStart, minDate(taperEnd, today));
      const tapered = today >= taperEnd && avgWeek > 0 && taperKm > 0 && taperKm <= 0.7 * avgWeek;
      q.push({ id: "taper", label: "Taper protocol: ease off in race week (≤70% of a normal week)", xp: 150, unit: "km",
               progress: Math.round(taperKm * 10) / 10, target: Math.round(0.7 * avgWeek * 10) / 10, doneOn: tapered ? taperEnd : null, lowerIsBetter: true, startsOn: taperStart });
      const race = (D.runs || []).find((r) => r.km >= 0.95 * km && r.date >= addDays(end, -1) && r.date <= addDays(end, 1));
      q.push({ id: "race", label: `Race day: ${km} km on ${ctx.shortDate(end)}`, xp: 400, unit: "km", progress: race ? race.km : 0, target: km, doneOn: race ? race.date : null });
    } else {
      const cert = player.certs.find((x) => x.id === c.cert_id) || { goal_hours: 30, name: "the exam" };
      const revs = player.revision.filter((r) => r.cert_id === c.cert_id && r.date >= start && r.date <= end);
      const minsOn = {}; revs.forEach((r) => (minsOn[r.date] = (minsOn[r.date] || 0) + r.minutes));
      const g = cert.goal_hours;
      q.push({ id: "hours", label: `Study plan: revise ${g} hours`, xp: 300, unit: "h", ...cumulative((d) => (minsOn[d] || 0) / 60, g) });
      q.push({ id: "often", label: `Little and often: revise on ${3 * weeks} different days`, xp: 200, unit: "days", ...cumulative((d) => (minsOn[d] ? 1 : 0), 3 * weeks) });
      const finalFrom = addDays(end, -14), fh = Math.max(5, Math.round(g * 0.25));
      const fin = cumulative((d) => (d >= finalFrom ? (minsOn[d] || 0) / 60 : 0), fh);
      q.push({ id: "final", label: `Final approach: ${fh} hours in the last 2 weeks`, xp: 200, unit: "h", ...fin });
      q.push({ id: "body", label: `Sound body: train on ${2 * weeks} days`, xp: 150, unit: "days",
               ...cumulative((d) => (["run", "gym", "active"].some((k) => awards(d).has(k)) ? 1 : 0), 2 * weeks) });
      const passed = cert.status === "passed" && cert.passed_on && cert.passed_on >= start && cert.passed_on <= addDays(end, 7) ? cert.passed_on : null;
      q.push({ id: "exam", label: `Exam day: pass ${cert.name}`, xp: 500, unit: "", progress: passed ? 1 : 0, target: 1, doneOn: passed });
    }
    for (const x of c.custom || []) q.push({ id: "custom-" + x.id, custom: x.id, label: x.label, xp: x.xp, unit: "", progress: x.done_on ? 1 : 0, target: 1, doneOn: x.done_on });
    q.forEach((x) => { if (x.doneOn && x.doneOn > today) x.doneOn = null; x.progress = Math.round(x.progress * 10) / 10; });
    const done = q.filter((x) => x.doneOn).length;
    const won = done === q.length ? q.map((x) => x.doneOn).sort().pop() : null;
    const status = won ? "won" : today < start ? "upcoming" : today <= addDays(end, 7) ? "active" : "ended";
    const week = Math.min(weeks, Math.max(1, Math.floor((new Date(today + "T12:00:00") - new Date(start + "T12:00:00")) / 604800000) + 1));
    return { ...c, weeks, week, quests: q, done, won, status, daysLeft: Math.round((new Date(end + "T12:00:00") - new Date(today + "T12:00:00")) / 86400000) };
  }

  function compute(R, D) {
    const today = ctx.todayISO();
    const entries = [];
    for (const [date, aw] of Object.entries(R.days)) for (const [id, label, xp] of aw) entries.push({ date, id, label, xp, kind: "fitness" });
    for (const [mon, aw] of Object.entries(R.weeks)) for (const [id, label, xp] of aw) {
      entries.push({ date: minDate(addDays(mon, 6), R.today.date), id, label, xp, kind: id === "w_chest" ? "chest" : "mission" });
    }

    // revision: 1 XP a minute, capped per day
    const certName = Object.fromEntries(player.certs.map((c) => [c.id, c.name]));
    const used = {};
    const revs = [...player.revision].sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    let mins = 0; const M = {};
    for (const r of revs) {
      const xp = Math.max(0, Math.min(r.minutes, REVISION_DAILY_CAP - (used[r.date] || 0)));
      used[r.date] = (used[r.date] || 0) + xp;
      entries.push({ date: r.date, id: "rev", label: `Revision: ${certName[r.cert_id] || "certification"} (${r.minutes} min)`, xp, kind: "study" });
      mins += r.minutes;
      M.first_revision = M.first_revision || r.date;
      if (mins >= 600) M.revision_10h = M.revision_10h || r.date;
      if (mins >= 3000) M.revision_50h = M.revision_50h || r.date;
    }
    const passed = player.certs.filter((c) => c.status === "passed" && c.passed_on).sort((a, b) => (a.passed_on < b.passed_on ? -1 : 1));
    passed.forEach((c, i) => {
      entries.push({ date: c.passed_on, id: "cert", label: `Certified: ${c.name}`, xp: CERT_PASS_XP, kind: "cert" });
      if (i === 0) M.first_cert = c.passed_on;
      if (i === 2) M.certs_3 = c.passed_on;
    });

    const campaigns = D ? (player.campaigns || []).map((c) => campaignState(c, R, D)) : [];
    for (const c of campaigns) {
      for (const x of c.quests.filter((x) => x.doneOn)) entries.push({ date: x.doneOn, id: "cq", label: `${c.name}: ${x.label.split(":")[0]}`, xp: x.xp, kind: "campaign" });
      if (c.won) {
        entries.push({ date: c.won, id: "cwin", label: `Campaign won: ${c.name}`, xp: CAMPAIGN_WIN_XP, kind: "campaign" });
        M.campaign_won = minDate(M.campaign_won, c.won);
      }
    }

    // streak: days you trained, hit a food target, revised or passed an exam (logging food or steps alone don't count)
    const STREAK = new Set(["run", "gym", "active", "protein", "under_cal", "rev", "cert"]);
    const active = new Set(entries.filter((e) => STREAK.has(e.id) && e.xp > 0).map((e) => e.date).filter((d) => d <= today));
    const sorted = [...active].sort();
    let run = 0, prev = null, longest = 0;
    for (const d of sorted) {
      run = prev && addDays(prev, 1) === d ? run + 1 : 1; prev = d;
      longest = Math.max(longest, run);
      if (run >= 7) M.streak_7 = M.streak_7 || d;
      if (run >= 30) M.streak_30 = M.streak_30 || d;
    }
    let streak = 0, cur = active.has(today) ? today : addDays(today, -1); // today not done yet doesn't break it
    while (active.has(cur)) { streak++; cur = addDays(cur, -1); }

    const ms = { ...R.milestones, ...M };
    let prevDone = "0000-00-00";
    const quests = MAIN_QUESTS.map((q) => {
      const dates = q.need.map((k) => ms[k]);
      let completedOn = null;
      if (prevDone && dates.every(Boolean)) completedOn = [...dates, prevDone].sort().pop();
      const out = { ...q, completedOn, status: completedOn ? "completed" : prevDone ? "active" : "locked" };
      prevDone = completedOn;
      return out;
    });
    quests.filter((q) => q.completedOn).forEach((q) => entries.push({ date: q.completedOn, id: q.id, label: `Main quest: ${q.name}`, xp: q.xp, kind: "quest" }));
    const achievements = ACHIEVEMENTS.map((a) => ({ ...a, unlockedOn: ms[a.id] || null }));
    achievements.filter((a) => a.unlockedOn).forEach((a) => entries.push({ date: a.unlockedOn, id: a.id, label: `Achievement: ${a.name}`, xp: a.xp, kind: "achievement" }));

    entries.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : b.xp - a.xp));
    const total = entries.reduce((s, e) => s + e.xp, 0);
    const L = R.levels;
    let li = 0; while (li + 1 < L.length && total >= L[li + 1].xp) li++;
    const lvl = L[li], next = L[li + 1] || null;
    const rewards = rewardTrack(L, lvl.level);
    const today_xp = entries.filter((e) => e.date === today).reduce((s, e) => s + e.xp, 0);
    return { entries, total, lvl, next, rewards, campaigns, streak, longest, quests, achievements, today_xp,
             revision_min: mins, revision_xp: entries.filter((e) => e.kind === "study").reduce((s, e) => s + e.xp, 0) };
  }

  // level-up ceremony + XP toasts
  function ceremony(G) {
    const seen = store.get("fr.rpg.level");
    if (seen && G.lvl.level > seen) {
      const el = document.createElement("div");
      el.className = "levelup";
      const won = G.rewards.track.filter((t) => t.item && !t.item.bought_on && t.level > seen && t.level <= G.lvl.level);
      el.innerHTML = `<div><small>LEVEL UP</small><b>${G.lvl.level}</b><p>${ctx.esc(G.lvl.title)}</p>
        ${won.map((t) => `<p style="color:var(--ink);letter-spacing:0;font-family:var(--text)">Reward unlocked: <b style="display:inline;font-size:inherit;font-family:inherit">${ctx.esc(t.item.name)}</b> (${money(t.item.price)})</p>`).join("")}
        <button class="btn">Continue the voyage</button></div>`;
      el.querySelector("button").onclick = () => el.remove();
      el.onclick = (ev) => { if (ev.target === el) el.remove(); };
      document.body.appendChild(el);
    }
    store.set("fr.rpg.level", G.lvl.level);
  }
  function toast(html) {
    const t = Object.assign(document.createElement("div"), { className: "toast", innerHTML: html });
    document.getElementById("toasts").appendChild(t);
    setTimeout(() => t.remove(), 3500);
  }

  // ---------- Command Deck ----------
  function renderDeck(report) {
    const R = report.rpg, { esc, fmt, shortDate } = ctx;
    if (!R) { document.getElementById("hero").innerHTML = '<p class="hint">RPG data appears after the next sync.</p>'; return; }
    const G = compute(R, report);
    const span = G.next ? G.next.xp - G.lvl.xp : 1, into = G.total - G.lvl.xp;
    const pctTo = G.next ? Math.min(100, (into / span) * 100) : 100;
    const passed = player.certs.filter((c) => c.status === "passed").length;
    const unlocked = G.achievements.filter((a) => a.unlockedOn).length;
    const r = 62, circ = 2 * Math.PI * r;

    document.getElementById("hero").innerHTML = `
      <div class="lvl-ring" aria-label="Level ${G.lvl.level}">
        <svg viewBox="0 0 150 150"><defs><linearGradient id="xpg" x1="0" x2="1"><stop offset="0" stop-color="#a98bff"/><stop offset="1" stop-color="#3de0ff"/></linearGradient></defs>
          <circle cx="75" cy="75" r="${r}" fill="none" stroke="rgba(0,0,0,.4)" stroke-width="9"/>
          <circle cx="75" cy="75" r="${r}" fill="none" stroke="url(#xpg)" stroke-width="9" stroke-linecap="round" stroke-dasharray="${(circ * pctTo) / 100} ${circ}" transform="rotate(-90 75 75)" style="filter:drop-shadow(0 0 6px #3de0ff)"/>
          <g class="orbit"><circle cx="75" cy="4" r="4" fill="#ffd166" style="filter:drop-shadow(0 0 6px #ffd166)"/></g>
        </svg>
        <div class="lvl-num"><div><small>LEVEL</small><b>${G.lvl.level}</b></div></div>
      </div>
      <div>
        <div class="who">
          ${ui.editCallsign
            ? `<form class="callsign-form" id="csForm"><input id="csIn" maxlength="40" value="${esc(player.profile.callsign)}" aria-label="Callsign"><input id="clsIn" maxlength="40" value="${esc(player.profile.class || "")}" placeholder="Class, e.g. Hybrid Athlete" aria-label="Class"><button class="btn small-btn">Save</button></form>`
            : `<h1>${esc(player.profile.callsign || "Commander")}</h1><span class="rank">${esc(G.lvl.title)}${player.profile.class ? " · " + esc(player.profile.class) : ""}</span><button class="icon-btn" id="csEdit">edit</button>`}
        </div>
        <div class="xpbar"><i style="width:${pctTo}%"></i></div>
        <div class="xpline"><span><b>${fmt(G.total)}</b> XP total</span>
          <span>${G.next ? `<b>${fmt(G.next.xp - G.total)}</b> XP to level ${G.next.level} · ${esc(G.next.title)}` : "Maximum level reached"}</span></div>
        <div class="hero-stats">
          <div><span>Streak</span><b>${G.streak}</b> <small class="hint">days · best ${G.longest}</small></div>
          <div><span>XP today</span><b>${fmt(G.today_xp)}</b></div>
          <div><span>Achievements</span><b>${unlocked}</b><small class="hint"> / ${G.achievements.length}</small></div>
          <div><span>Certifications</span><b>${passed}</b><small class="hint"> / ${player.certs.length}</small></div>
        </div>
        ${rewardLine(G)}
      </div>`;
    const ed = document.getElementById("csEdit");
    if (ed) ed.onclick = () => { ui.editCallsign = true; renderDeck(report); document.getElementById("csIn").focus(); };
    const f = document.getElementById("csForm");
    if (f) f.onsubmit = async (ev) => {
      ev.preventDefault();
      player.profile = { callsign: document.getElementById("csIn").value.trim() || "Commander", class: document.getElementById("clsIn").value.trim() };
      ui.editCallsign = false; await save(); renderDeck(report);
    };

    renderCampaigns(report, G);

    // daily directives
    const T = R.today;
    const nutritionLag = T.nutrition_to && T.nutrition_to < T.date;
    document.getElementById("dirHint").textContent = `today, ${shortDate(T.date)}`;
    const revToday = player.revision.filter((x) => x.date === ctx.todayISO()).reduce((s, x) => s + x.minutes, 0);
    const dirs = [...T.directives, { id: "revise", label: "Revise for a certification", xp: "1/min", done: revToday > 0, detail: revToday ? `${revToday} min today` : "", link: "#certs" }];
    document.getElementById("directives").innerHTML = dirs.map((d) => questItem(d.done, d.label, d.detail, `+${d.xp} XP`, null, d.link)).join("") +
      (nutritionLag ? `<li class="note"><span></span><span class="d">Food data runs to ${shortDate(T.nutrition_to)}. Upload your MacroFactor export and the XP is backdated.</span><span></span></li>` : "");

    // weekly missions
    const W = R.week, allDone = W.missions.every((m) => m.done);
    document.getElementById("weekMissionHint").textContent = `week of ${shortDate(W.start)}`;
    document.getElementById("missions").innerHTML = W.missions.map((m) =>
      questItem(m.done, m.label, `${fmt(m.progress, m.unit === "km" ? 1 : 0)} / ${fmt(m.target, 0)} ${m.unit}`, `+${m.xp} XP`, Math.min(1, m.progress / m.target))).join("") +
      `<li class="chest ${allDone ? "done" : ""}"><span class="chk">${allDone ? "✓" : "✦"}</span><div><b>Supply cache</b><span class="d">complete every weekly mission</span></div><span class="xp-tag">+${R.chest_xp} XP</span></li>`;

    // main quests
    document.getElementById("mainQuests").innerHTML = G.quests.map((q, i) => `<li class="${q.status}">
      <span class="n">CHAPTER ${i + 1}${q.status === "completed" ? " ✓" : q.status === "active" ? " · ACTIVE" : ""}</span>
      <b>${q.status === "locked" ? "Locked" : esc(q.name)}</b><p>${esc(q.desc)}</p>
      <span class="xp-tag">${q.completedOn ? "Completed " + shortDate(q.completedOn) : `+${q.xp} XP`}</span></li>`).join("");

    // log + achievements
    document.getElementById("xpLog").innerHTML = G.entries.slice(0, 40).map((e) =>
      `<li><span class="when">${shortDate(e.date)}</span><span>${esc(e.label)}<span class="k">${e.kind}</span></span><span class="xp-tag">+${e.xp}</span></li>`).join("")
      || '<li><span></span><span class="hint">No XP yet. Your first run, gym session or meal log starts the log.</span><span></span></li>';
    document.getElementById("achHint").textContent = `${unlocked} of ${G.achievements.length} unlocked · the rest stay classified until earned`;
    document.getElementById("achievements").innerHTML = G.achievements.map((a) => a.unlockedOn
      ? `<div class="badge"><div class="glyph">${a.glyph}</div><b>${esc(a.name)}</b><span>${shortDate(a.unlockedOn)} · +${a.xp} XP</span></div>`
      : `<div class="badge locked"><div class="glyph">?</div><b>Classified</b><span>${esc(a.hint)}</span></div>`).join("");

    const cfg = R.config;
    document.getElementById("xpRules").innerHTML = `<div class="table-wrap" style="max-height:none"><table><tbody>
      <tr><td>Run</td><td>10 XP + 2 per km (max 60 a day)</td></tr>
      <tr><td>Gym session</td><td>25 XP each (max 2 a day)</td></tr>
      <tr><td>Other training (20+ min)</td><td>10 XP</td></tr>
      <tr><td>${fmt(cfg.steps)}+ steps</td><td>10 XP</td></tr>
      <tr><td>Food logged</td><td>5 XP</td></tr>
      <tr><td>Protein target hit</td><td>20 XP (target from MacroFactor, otherwise 1.6 g per kg bodyweight)</td></tr>
      <tr><td>Under calorie target</td><td>20 XP, when at least 60% of the target was logged; +10 XP more if protein was hit too</td></tr>
      <tr><td>Weekly missions</td><td>Run ${fmt(cfg.weekly_km)} km (100), ${cfg.weekly_gym} gym sessions (75), protein on 5 days (75), under calories on 5 days (75), a rest day (25); all five: supply cache +${R.chest_xp}</td></tr>
      <tr><td>Revision</td><td>1 XP per minute, up to ${REVISION_DAILY_CAP} a day</td></tr>
      <tr><td>Certification passed</td><td>${fmt(CERT_PASS_XP)} XP</td></tr>
      <tr><td>Seasonal campaign quests</td><td>150–500 XP each; +${CAMPAIGN_WIN_XP} XP for winning the whole campaign</td></tr>
      <tr><td>Main quests and achievements</td><td>Bonus XP shown on each</td></tr>
      </tbody></table></div>
      <p class="hint">Levels are exponential: up to level 15 each needs 20% more XP than the last, then 2% more (level 10 ≈ ${fmt(R.levels[9].xp)} XP, level 20 ≈ ${fmt(R.levels[19].xp)}, level 50 ≈ ${fmt(R.levels[49].xp)}, level 100 ≈ ${fmt(R.levels[99].xp)}). Every 5th level can unlock an item from your wish list. Fitness XP is worked out at each sync (every 3 hours) and kept permanently; the last ${21} days are recalculated so late food uploads still count. Revision XP shows straight away.</p>`;
    ceremony(G);
  }

  function renderCampaigns(report, G) {
    const { esc, fmt, shortDate, todayISO } = ctx;
    const el = document.getElementById("campaign");
    const live = G.campaigns.filter((c) => c.status === "active" || c.status === "upcoming" || (c.status === "won" && c.target_date >= addDays(todayISO(), -7)));
    const past = G.campaigns.filter((c) => !live.includes(c));
    const showForm = ui.planCampaign || !live.length;
    const openCerts = player.certs.filter((c) => c.status !== "passed");
    const minTarget = addDays(todayISO(), 7);
    const form = `
      <form id="campForm" class="camp-form">
        <div class="form-row"><label>Campaign name<input name="name" required maxlength="80" placeholder="e.g. Spring half marathon"></label>
          <label>Type<select name="kind" id="campKind"><option value="race">Race</option><option value="exam">Exam</option></select></label></div>
        <div class="form-row"><label>Race or exam date<input name="target_date" type="date" required min="${minTarget}"></label>
          <label>Length<select name="weeks"><option value="8">8 weeks</option><option value="7">7 weeks</option><option value="6">6 weeks</option></select></label></div>
        <div class="form-row" data-for="race"><label>Distance<select name="distance">${RACES.map(([n, k]) => `<option value="${k}">${n} (${k} km)</option>`).join("")}<option value="custom">Other…</option></select></label>
          <label>Other distance (km)<input name="custom_km" type="number" min="1" max="200" step="0.1" placeholder="only for Other"></label></div>
        <div data-for="exam" hidden>${openCerts.length ? `<label>Certification<select name="cert_id">${openCerts.map((c) => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join("")}</select></label>`
          : '<p class="hint">Add the certification on the <a href="#certs">Certifications</a> page first.</p>'}</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap"><button class="btn small-btn">Launch campaign</button>${live.length ? '<button type="button" class="btn ghost small-btn" id="campCancel">Cancel</button>' : ""}</div>
        <p class="hint" style="margin:0">The campaign runs for the weeks before the date (or from today, if that's sooner) and builds its own quests: volume, long run, consistency, strength, fuel, taper and race day for a race; study hours, little-and-often, final approach, training and exam day for an exam. Win them all for +${CAMPAIGN_WIN_XP} XP.</p>
      </form>`;

    const card = (c) => {
      const when = c.status === "upcoming" ? `starts ${shortDate(c.start_date)}` : c.status === "won" ? "campaign won" : c.daysLeft > 0 ? `week ${c.week} of ${c.weeks} · ${c.daysLeft} days to go` : c.daysLeft === 0 ? "today is the day" : "debrief";
      return `<div class="camp ${c.status}">
        <div class="camp-head">
          <div><span class="camp-kind">${c.kind === "race" ? "RACE CAMPAIGN" : "EXAM CAMPAIGN"} · ${shortDate(c.target_date)}</span><h3>${esc(c.name)}</h3><span class="hint">${when}</span></div>
          <div class="camp-score"><b>${c.done}</b>/${c.quests.length}<small>quests</small></div>
        </div>
        <div class="xpbar"><i style="width:${(c.done / c.quests.length) * 100}%"></i></div>
        <ul class="quests">${c.quests.map((x) => {
          const prog = x.custom ? null : x.lowerIsBetter ? null : Math.min(1, x.target ? x.progress / x.target : 0);
          const detail = x.lowerIsBetter && !x.doneOn ? (todayISO() < x.startsOn ? `race week starts ${shortDate(x.startsOn)}: keep it under 70% of your average week` : `${fmt(x.progress, 1)} km so far · stay at or under ${fmt(x.target, 1)} km`) : x.custom ? (x.doneOn ? `done ${shortDate(x.doneOn)}` : "tick it off when it's done") : x.unit ? `${fmt(x.progress, x.unit === "km" || x.unit === "h" ? 1 : 0)} / ${fmt(x.target, x.unit === "km" || x.unit === "h" ? 1 : 0)} ${x.unit}` : x.doneOn ? `done ${shortDate(x.doneOn)}` : "";
          const label = x.custom ? `<button class="icon-btn" data-tick="${esc(c.id)}|${esc(x.custom)}" style="text-decoration:none;color:inherit;font-weight:600">${esc(x.label)}</button>` : null;
          return label
            ? `<li class="${x.doneOn ? "done" : ""}"><span class="chk">${x.doneOn ? "✓" : ""}</span><div><b>${label}</b><span class="d">${esc(detail)}</span></div><span class="xp-tag">+${x.xp} XP</span></li>`
            : questItem(!!x.doneOn, x.label, detail, `+${x.xp} XP`, prog);
        }).join("")}
          <li class="chest ${c.won ? "done" : ""}"><span class="chk">${c.won ? "✓" : "⚑"}</span><div><b>Campaign victory</b><span class="d">complete every quest</span></div><span class="xp-tag">+${CAMPAIGN_WIN_XP} XP</span></li>
        </ul>
        <form class="custom-q" data-camp="${esc(c.id)}"><input name="label" maxlength="120" placeholder="Add your own quest, e.g. recce the race route" required>
          <select name="xp"><option value="50">+50</option><option value="100" selected>+100</option><option value="200">+200</option></select><button class="btn ghost small-btn">Add</button></form>
        <button class="more-btn" data-abandon="${esc(c.id)}">Abandon campaign</button>
      </div>`;
    };
    el.innerHTML = `<div class="card-h"><h2>Seasonal campaign</h2>${live.length && !showForm ? '<button class="btn ghost small-btn" id="campPlan">Plan another</button>' : '<span class="hint">a 6–8 week arc toward a race or an exam</span>'}</div>
      ${live.map(card).join("")}${showForm ? form : ""}
      ${past.length ? `<details class="camp-archive"><summary class="hint">Campaign archive (${past.length})</summary><ul class="log">${past.map((c) =>
        `<li><span class="when">${shortDate(c.target_date)}</span><span>${esc(c.name)}<span class="k">${c.won ? "won" : `${c.done}/${c.quests.length} quests`}</span></span><button class="more-btn" data-abandon="${esc(c.id)}">Remove</button></li>`).join("")}</ul></details>` : ""}`;

    const kindSel = document.getElementById("campKind");
    if (kindSel) kindSel.onchange = () => el.querySelectorAll("[data-for]").forEach((x) => (x.hidden = x.dataset.for !== kindSel.value));
    const plan = document.getElementById("campPlan"); if (plan) plan.onclick = () => { ui.planCampaign = true; ctx.rerender(); };
    const cancel = document.getElementById("campCancel"); if (cancel) cancel.onclick = () => { ui.planCampaign = false; ctx.rerender(); };
    const f = document.getElementById("campForm");
    if (f) f.onsubmit = async (ev) => {
      ev.preventDefault();
      const d = new FormData(f), kind = d.get("kind"), target = d.get("target_date"), weeks = +d.get("weeks");
      if (!target || target < minTarget) { ctx.banner("Pick a date at least a week away."); return; }
      const km = d.get("distance") === "custom" ? +d.get("custom_km") : +d.get("distance");
      if (kind === "race" && !(km >= 1 && km <= 200)) { ctx.banner("Enter a race distance between 1 and 200 km."); return; }
      if (kind === "exam" && !d.get("cert_id")) { ctx.banner("Add the certification first, on the Certifications page."); return; }
      const start = [addDays(target, -7 * weeks), todayISO()].sort().pop();
      player.campaigns.push({ id: String(Date.now()), name: String(d.get("name")).trim(), kind, target_date: target, start_date: start, weeks,
                              distance_km: kind === "race" ? km : null, cert_id: kind === "exam" ? d.get("cert_id") : null, custom: [], created_on: todayISO() });
      ui.planCampaign = false;
      if (await save()) { toast(`Campaign launched: <b>${esc(String(d.get("name")))}</b>`); ctx.rerender(); }
    };
    el.querySelectorAll("form.custom-q").forEach((cf) => (cf.onsubmit = async (ev) => {
      ev.preventDefault();
      const c = player.campaigns.find((x) => x.id === cf.dataset.camp), d = new FormData(cf);
      c.custom = c.custom || [];
      c.custom.push({ id: String(Date.now()), label: String(d.get("label")).trim().slice(0, 120), xp: +d.get("xp"), done_on: null });
      if (await save()) ctx.rerender();
    }));
    el.querySelectorAll("[data-tick]").forEach((b) => (b.onclick = async () => {
      const [cid, qid] = b.dataset.tick.split("|");
      const x = (player.campaigns.find((c) => c.id === cid).custom || []).find((y) => y.id === qid);
      x.done_on = x.done_on ? null : todayISO();
      if (await save()) { if (x.done_on) toast(`<b>+${x.xp} XP</b> · ${esc(x.label)}`); ctx.rerender(); }
    }));
    el.querySelectorAll("[data-abandon]").forEach((b) => (b.onclick = async () => {
      const c = player.campaigns.find((x) => x.id === b.dataset.abandon);
      if (!confirm(`Remove the campaign "${c.name}"? Its quest XP is removed too.`)) return;
      player.campaigns = player.campaigns.filter((x) => x.id !== c.id);
      if (await save()) ctx.rerender();
    }));
  }

  function rewardLine(G) {
    const { esc, fmt } = ctx;
    const ready = G.rewards.track.filter((t) => t.unlocked && t.item && !t.item.bought_on);
    const next = G.rewards.track.find((t) => !t.unlocked && t.item);
    if (ready.length) return `<a class="next-reward ready" href="#rewards"><span>🎁</span><span><b>Reward unlocked:</b> ${esc(ready[0].item.name)} (${money(ready[0].item.price)})${ready.length > 1 ? ` and ${ready.length - 1} more` : ""}. Treat yourself, then mark it bought.</span></a>`;
    if (next) return `<a class="next-reward" href="#rewards"><span>🎁</span><span><b>Next reward:</b> ${esc(next.item.name)} (${money(next.item.price)}) at level ${next.level} · ${fmt(next.xp - G.total)} XP to go</span></a>`;
    return `<a class="next-reward" href="#rewards"><span>🎁</span><span>Add things you want to your <b>wish list</b> and they become level rewards.</span></a>`;
  }

  function questItem(done, label, detail, xp, prog, link) {
    const { esc } = ctx;
    return `<li class="${done ? "done" : ""}"><span class="chk">${done ? "✓" : ""}</span>
      <div><b>${link ? `<a href="${link}" style="color:inherit">${esc(label)}</a>` : esc(label)}</b>${detail ? `<span class="d">${esc(detail)}</span>` : ""}
      ${prog != null ? `<div class="prog"><i style="width:${Math.round(prog * 100)}%"></i></div>` : ""}</div>
      <span class="xp-tag">${esc(xp)}</span></li>`;
  }

  // ---------- Certifications ----------
  function renderCerts(report) {
    const { esc, fmt, shortDate, todayISO } = ctx;
    const el = document.getElementById("certsPage");
    const G = report.rpg ? compute(report.rpg, report) : null;
    const minsBy = {}; player.revision.forEach((r) => (minsBy[r.cert_id] = (minsBy[r.cert_id] || 0) + r.minutes));
    const passed = player.certs.filter((c) => c.status === "passed");
    const upcoming = player.certs.filter((c) => c.status !== "passed" && c.target_date && c.target_date >= todayISO()).sort((a, b) => (a.target_date < b.target_date ? -1 : 1))[0];
    const days = (iso) => Math.round((new Date(iso + "T12:00:00") - new Date(todayISO() + "T12:00:00")) / 86400000);
    const order = { studying: 0, planned: 1, passed: 2 };
    const certs = [...player.certs].sort((a, b) => order[a.status] - order[b.status]);

    el.innerHTML = `
      <section class="tiles">
        <div class="tile"><div class="label">Certified</div><div class="value">${passed.length}<small>/ ${player.certs.length}</small></div></div>
        <div class="tile"><div class="label">Hours revised</div><div class="value">${fmt(G ? G.revision_min / 60 : 0, 1)}<small>h</small></div></div>
        <div class="tile"><div class="label">Revision XP</div><div class="value">${fmt(G ? G.revision_xp : 0)}<small>XP</small></div></div>
        <div class="tile"><div class="label">Next exam</div><div class="value">${upcoming ? days(upcoming.target_date) : "–"}<small>${upcoming ? "days" : ""}</small></div><span class="delta">${upcoming ? esc(upcoming.name) : "set a target date on a certification"}</span></div>
      </section>
      <section class="card">
        <div class="card-h"><h2>Certification quests</h2><span class="hint">1 XP per minute revised (up to ${REVISION_DAILY_CAP} a day) · ${fmt(CERT_PASS_XP)} XP for passing</span></div>
        <div class="cert-grid">${certs.map((c) => certCard(c, minsBy[c.id] || 0, days)).join("")}
          <div class="card add-cert" style="box-shadow:none">
            <h3 style="color:var(--ink)">Add a certification</h3>
            <form id="addCert">
              <label>Name<input name="name" required maxlength="120" placeholder="e.g. Google Cloud Digital Leader"></label>
              <div class="form-row"><label>Provider<input name="provider" maxlength="80"></label>
                <label>Study goal (hours)<input name="goal_hours" type="number" min="1" max="500" value="30"></label></div>
              <label>Target exam date<input name="target_date" type="date"></label>
              <button class="btn">Add quest</button>
            </form>
          </div>
        </div>
      </section>
      <section class="card">
        <div class="card-h"><h2>Revision log</h2><span class="hint">latest sessions</span></div>
        <div class="table-wrap"><table><thead><tr><th>Date</th><th>Certification</th><th class="num">Minutes</th><th>Note</th><th></th></tr></thead><tbody>${
          [...player.revision].sort((a, b) => (a.date < b.date ? 1 : -1)).slice(0, 100).map((r) => `<tr><td>${shortDate(r.date)}</td>
            <td>${esc((player.certs.find((c) => c.id === r.cert_id) || {}).name || "")}</td><td class="num">${r.minutes}</td>
            <td style="white-space:normal">${esc(r.note || "")}</td><td><button class="more-btn" data-delrev="${esc(r.id)}">Delete</button></td></tr>`).join("")
          || '<tr><td colspan="5" class="hint">No revision logged yet.</td></tr>'}</tbody></table></div>
      </section>`;

    el.querySelector("#addCert").onsubmit = async (ev) => {
      ev.preventDefault();
      const f = new FormData(ev.target);
      const name = String(f.get("name")).trim(); if (!name) return;
      const base = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 30) || "cert";
      let id = base, i = 2; while (player.certs.some((c) => c.id === id)) id = `${base}-${i++}`;
      player.certs.push({ id, name, provider: String(f.get("provider")).trim(), status: "planned", goal_hours: +f.get("goal_hours") || 30,
                          target_date: f.get("target_date") || null, passed_on: null, notes: "", placeholder: false });
      if (await save()) { toast(`New quest: <b>${esc(name)}</b>`); ctx.rerender(); }
    };
    el.querySelectorAll("[data-delrev]").forEach((b) => (b.onclick = async () => {
      player.revision = player.revision.filter((r) => r.id !== b.dataset.delrev);
      if (await save()) ctx.rerender();
    }));
    el.querySelectorAll("[data-act]").forEach((b) => (b.onclick = () => action(b.dataset.act, b.dataset.id)));
    el.querySelectorAll("form[data-rev]").forEach((f) => (f.onsubmit = async (ev) => {
      ev.preventDefault();
      const id = f.dataset.rev, minutes = Math.round(+f.querySelector("[name=minutes]").value);
      if (!(minutes >= 1 && minutes <= 720)) { ctx.banner("Enter between 1 and 720 minutes."); return; }
      const c = player.certs.find((x) => x.id === id);
      const date = f.querySelector("[name=date]").value || todayISO();
      const before = compute(report.rpg || emptyR(), report).total;
      player.revision.push({ id: String(Date.now()), cert_id: id, date, minutes, note: f.querySelector("[name=note]").value.trim() });
      if (c.status === "planned") c.status = "studying";
      c.placeholder = false;
      ui.open = null;
      if (await save()) { toast(`<b>+${compute(report.rpg || emptyR(), report).total - before} XP</b> · ${minutes} min on ${esc(c.name)}`); ctx.rerender(); }
    }));
    el.querySelectorAll(".mins button").forEach((b) => (b.onclick = () => { b.closest("form").querySelector("[name=minutes]").value = b.dataset.m; }));
    el.querySelectorAll("form[data-edit]").forEach((f) => (f.onsubmit = async (ev) => {
      ev.preventDefault();
      const c = player.certs.find((x) => x.id === f.dataset.edit), d = new FormData(f);
      Object.assign(c, { name: String(d.get("name")).trim() || c.name, provider: String(d.get("provider")).trim(), goal_hours: +d.get("goal_hours") || c.goal_hours,
                         target_date: d.get("target_date") || null, status: d.get("status"), notes: String(d.get("notes")).trim(), placeholder: false });
      if (c.status === "passed" && !c.passed_on) c.passed_on = todayISO();
      if (c.status !== "passed") c.passed_on = null;
      ui.edit = null;
      if (await save()) ctx.rerender();
    }));
  }

  const emptyR = () => ({ days: {}, weeks: {}, milestones: {}, levels: [{ level: 1, xp: 0, title: "Cadet" }], today: { date: ctx.todayISO() } });

  async function action(act, id) {
    const c = player.certs.find((x) => x.id === id);
    if (act === "log") { ui.open = ui.open === id ? null : id; ui.edit = null; ctx.rerender(); return; }
    if (act === "edit") { ui.edit = ui.edit === id ? null : id; ui.open = null; ctx.rerender(); return; }
    if (act === "delete") {
      const n = player.revision.filter((r) => r.cert_id === id).length;
      if (!confirm(`Delete ${c.name}${n ? ` and its ${n} revision session${n === 1 ? "" : "s"}` : ""}? Its XP is removed too.`)) return;
      player.certs = player.certs.filter((x) => x.id !== id);
      player.revision = player.revision.filter((r) => r.cert_id !== id);
      if (await save()) ctx.rerender();
      return;
    }
    if (act === "pass") {
      const when = prompt(`Passed ${c.name}? Enter the exam date (YYYY-MM-DD):`, ctx.todayISO());
      if (!when || !/^\d{4}-\d{2}-\d{2}$/.test(when)) return;
      Object.assign(c, { status: "passed", passed_on: when, placeholder: false });
      if (await save()) { toast(`<b>+${CERT_PASS_XP} XP</b> · Certified: ${ctx.esc(c.name)}`); ctx.rerender(); }
    }
  }

  function certCard(c, mins, days) {
    const { esc, fmt, shortDate, todayISO } = ctx;
    const pct = Math.min(100, (mins / 60 / c.goal_hours) * 100);
    const due = c.target_date && c.status !== "passed" ? days(c.target_date) : null;
    const logForm = ui.open === c.id ? `
      <form data-rev="${c.id}">
        <div class="chips mins">${[15, 30, 45, 60, 90].map((m) => `<button type="button" data-m="${m}">${m} min</button>`).join("")}</div>
        <div class="form-row"><label>Minutes<input name="minutes" type="number" min="1" max="720" value="30" required></label>
          <label>Date<input name="date" type="date" value="${todayISO()}" max="${todayISO()}"></label></div>
        <label>What did you cover?<input name="note" maxlength="300" placeholder="e.g. IAM practice questions"></label>
        <button class="btn">Log revision</button>
      </form>` : "";
    const editForm = ui.edit === c.id ? `
      <form data-edit="${c.id}">
        <label>Name<input name="name" maxlength="120" value="${esc(c.name)}" required></label>
        <div class="form-row"><label>Provider<input name="provider" maxlength="80" value="${esc(c.provider)}"></label>
          <label>Study goal (hours)<input name="goal_hours" type="number" min="1" max="500" value="${c.goal_hours}"></label></div>
        <div class="form-row"><label>Target exam date<input name="target_date" type="date" value="${c.target_date || ""}"></label>
          <label>Status<select name="status">${["planned", "studying", "passed"].map((s) => `<option ${s === c.status ? "selected" : ""}>${s}</option>`).join("")}</select></label></div>
        <label>Notes<textarea name="notes" maxlength="1000" rows="2">${esc(c.notes || "")}</textarea></label>
        <button class="btn">Save changes</button>
      </form>` : "";
    return `<div class="card cert" style="box-shadow:none">
      <div class="top-row"><div><h3>${esc(c.name)}</h3><span class="prov">${esc(c.provider || "")}</span></div><span class="status ${c.status}">${c.status}</span></div>
      ${c.placeholder ? '<span class="placeholder-note">Example quest: edit it or delete it to make this list yours.</span>' : ""}
      <div style="height:8px;border-radius:4px;background:rgba(0,0,0,.35);overflow:hidden"><i style="display:block;height:100%;width:${pct}%;background:${c.status === "passed" ? "var(--gold)" : "linear-gradient(90deg,var(--violet),var(--cyan))"}"></i></div>
      <div class="meta"><span><b>${fmt(mins / 60, 1)}</b> / ${c.goal_hours} h revised</span>
        ${c.status === "passed" ? `<span>Passed <b>${shortDate(c.passed_on)}</b> · +${fmt(CERT_PASS_XP)} XP</span>` : due != null ? `<span>Exam in <b>${due}</b> days</span>` : ""}</div>
      ${c.notes ? `<p class="hint" style="margin:0">${esc(c.notes)}</p>` : ""}
      <div class="sim"><span class="glyph">⌖</span><span><b style="color:var(--ink)">Training simulation</b> · a learning game for this course is on the roadmap</span></div>
      <div class="actions">
        ${c.status !== "passed" ? `<button class="btn small-btn" data-act="log" data-id="${c.id}">Log revision</button><button class="btn gold small-btn" data-act="pass" data-id="${c.id}">Mark as passed</button>` : ""}
        <button class="btn ghost small-btn" data-act="edit" data-id="${c.id}">Edit</button>
        <button class="btn danger small-btn" data-act="delete" data-id="${c.id}">Delete</button>
      </div>
      ${logForm}${editForm}
    </div>`;
  }

  // ---------- Rewards (wish list) ----------
  function renderRewards(report) {
    const { esc, fmt, shortDate, todayISO } = ctx;
    const el = document.getElementById("rewardsPage");
    const R = report.rpg;
    const G = R ? compute(R, report) : null;
    const cur = G ? G.lvl.level : 1, total = G ? G.total : 0;
    const RT = G ? G.rewards : rewardTrack([{ level: 1, xp: 0 }], 1);
    const ready = RT.track.filter((t) => t.unlocked && t.item && !t.item.bought_on);
    const next = RT.track.find((t) => !t.unlocked && t.item);
    const link = (w) => (/^https?:\/\//i.test(w.url || "") ? `<a href="${esc(w.url)}" target="_blank" rel="noopener noreferrer">${esc(w.name)}</a>` : esc(w.name));
    const value = player.wishlist.filter((w) => !w.bought_on).reduce((s, w) => s + w.price, 0);

    el.innerHTML = `
      <section class="tiles">
        <div class="tile"><div class="label">Level</div><div class="value">${cur}</div><span class="delta">${G ? esc(G.lvl.title) : ""}</span></div>
        <div class="tile"><div class="label">Ready to claim</div><div class="value">${ready.length}</div><span class="delta">${ready.length ? esc(ready[0].item.name) : "nothing unlocked yet"}</span></div>
        <div class="tile"><div class="label">Next reward</div><div class="value">${next ? "L" + next.level : "–"}</div><span class="delta">${next ? `${fmt(next.xp - total)} XP to go` : "add a wish that fits a band"}</span></div>
        <div class="tile"><div class="label">Wish list</div><div class="value">${player.wishlist.filter((w) => !w.bought_on).length}<small>items</small></div><span class="delta">${money(value)} still to earn</span></div>
      </section>
      <section class="card">
        <div class="card-h"><h2>Reward track</h2><span class="hint">one wish per milestone · only items from your wish list · ★ landmark levels</span></div>
        <div class="track">${RT.track.map((t) => `
          <div class="milestone ${t.landmark ? "landmark" : t.big ? "big" : ""} ${t.item ? (t.item.bought_on ? "bought" : t.unlocked ? "ready" : "") : "empty"} ${t.unlocked ? "unlocked" : ""}">
            <span class="n">LEVEL ${t.level}${t.landmark ? " ★" : ""}</span>
            <span class="band">${money(t.min)}–${money(t.max)}</span>
            ${t.item ? `<b>${link(t.item)}</b><span class="price">${money(t.item.price)}</span>` : `<b class="none">No wish in this range yet</b>`}
            <span class="st">${!t.item ? "" : t.item.bought_on ? `✓ Bought ${shortDate(t.item.bought_on)}` : t.unlocked ? `<button class="btn gold small-btn" data-buy="${esc(t.item.id)}">Mark as bought</button>` : `${fmt(Math.max(0, t.xp - total))} XP to go`}</span>
          </div>`).join("")}
        </div>
      </section>
      <section class="grid two">
        <div class="card">
          <div class="card-h"><h2>Wish list</h2><span class="hint">things you want · earliest added gets the first matching milestone</span></div>
          <div class="table-wrap"><table><thead><tr><th>Item</th><th class="num">Price</th><th>Milestone</th><th></th></tr></thead><tbody>${
            player.wishlist.map((w) => ui.editWish === w.id ? `<tr><td colspan="4">${wishForm(w)}</td></tr>` : `<tr>
              <td style="white-space:normal">${link(w)}${w.notes ? `<br><span class="hint">${esc(w.notes)}</span>` : ""}</td>
              <td class="num">${money(w.price)}</td>
              <td>${w.bought_on ? `✓ bought` : RT.levelOf[w.id] ? `Level ${RT.levelOf[w.id]}${cur >= RT.levelOf[w.id] ? " · unlocked" : ""}` : `<span class="hint">waiting: no free band fits</span>`}</td>
              <td style="text-align:right"><button class="more-btn" data-editwish="${esc(w.id)}">Edit</button> <button class="more-btn" data-delwish="${esc(w.id)}">Delete</button></td></tr>`).join("")
            || '<tr><td colspan="4" class="hint">Nothing yet. Add the first thing you want below.</td></tr>'}</tbody></table></div>
          ${RT.waiting.length ? `<p class="hint">${RT.waiting.length} item${RT.waiting.length > 1 ? "s are" : " is"} waiting because every milestone whose band covers the price is already taken. Widen a band below, or it moves up when a matching item is deleted.</p>` : ""}
          <h3 style="margin-top:14px;color:var(--ink)">Add a wish</h3>${wishForm(null)}
        </div>
        <details class="card rules" style="align-self:start">
          <summary><h2>Price bands</h2></summary>
          <p class="hint">The price range each milestone accepts. Levels ending in 0 take bigger treats than the 5s around them; ★ landmark levels take the biggest.</p>
          <form id="bandForm"><div class="table-wrap" style="max-height:none"><table><thead><tr><th>Level</th><th>From £</th><th>To £</th></tr></thead><tbody>${
            bands().map((b) => `<tr><td>${b.level}${LANDMARKS.has(b.level) ? " ★" : ""}</td>
              <td><input class="band-in" type="number" min="0" step="1" name="min-${b.level}" value="${b.min}"></td>
              <td><input class="band-in" type="number" min="0" step="1" name="max-${b.level}" value="${b.max}"></td></tr>`).join("")}</tbody></table></div>
            <div class="actions" style="display:flex;gap:6px;margin-top:10px"><button class="btn small-btn">Save bands</button><button type="button" class="btn ghost small-btn" id="bandReset">Reset to defaults</button></div>
          </form>
        </details>
      </section>`;

    const readWish = (f) => {
      const d = new FormData(f), price = Math.round(+d.get("price") * 100) / 100;
      if (!(price >= 0 && price <= 100000)) { ctx.banner("Enter a price between £0 and £100,000."); return null; }
      const url = String(d.get("url") || "").trim();
      if (url && !/^https?:\/\//i.test(url)) { ctx.banner("Links must start with http:// or https://"); return null; }
      return { name: String(d.get("name")).trim().slice(0, 120), price, url, notes: String(d.get("notes") || "").trim().slice(0, 300) };
    };
    el.querySelectorAll("form[data-wish]").forEach((f) => (f.onsubmit = async (ev) => {
      ev.preventDefault();
      const v = readWish(f); if (!v || !v.name) return;
      const id = f.dataset.wish;
      if (id === "new") player.wishlist.push({ id: String(Date.now()), ...v, added_on: todayISO(), bought_on: null });
      else Object.assign(player.wishlist.find((w) => w.id === id), v);
      ui.editWish = null;
      if (await save()) {
        const lv = rewardTrack(R ? R.levels : [{ level: 1, xp: 0 }], cur).levelOf[id === "new" ? player.wishlist[player.wishlist.length - 1].id : id];
        toast(lv ? `<b>${esc(v.name)}</b> is your level ${lv} reward` : `<b>${esc(v.name)}</b> added · waiting for a milestone that fits ${money(v.price)}`);
        ctx.rerender();
      }
    }));
    el.querySelectorAll("[data-cancelwish]").forEach((b) => (b.onclick = () => { ui.editWish = null; ctx.rerender(); }));
    el.querySelectorAll("[data-editwish]").forEach((b) => (b.onclick = () => { ui.editWish = b.dataset.editwish; ctx.rerender(); }));
    el.querySelectorAll("[data-delwish]").forEach((b) => (b.onclick = async () => {
      const w = player.wishlist.find((x) => x.id === b.dataset.delwish);
      if (!confirm(`Remove ${w.name} from your wish list?`)) return;
      player.wishlist = player.wishlist.filter((x) => x.id !== w.id);
      if (await save()) ctx.rerender();
    }));
    el.querySelectorAll("[data-buy]").forEach((b) => (b.onclick = async () => {
      const w = player.wishlist.find((x) => x.id === b.dataset.buy);
      w.bought_on = todayISO();
      if (await save()) { toast(`Enjoy it: <b>${esc(w.name)}</b>`); ctx.rerender(); }
    }));
    el.querySelector("#bandForm").onsubmit = async (ev) => {
      ev.preventDefault();
      const d = new FormData(ev.target);
      const nb = bands().map((b) => ({ level: b.level, min: +d.get("min-" + b.level), max: +d.get("max-" + b.level) }));
      if (nb.some((b) => !(b.min >= 0 && b.max >= b.min))) { ctx.banner("Each band needs a 'from' price no higher than its 'to' price."); return; }
      player.reward_bands = nb;
      if (await save()) { toast("Price bands saved"); ctx.rerender(); }
    };
    el.querySelector("#bandReset").onclick = async () => { player.reward_bands = null; if (await save()) ctx.rerender(); };
  }

  function wishForm(w) {
    const { esc } = ctx;
    return `<form data-wish="${w ? esc(w.id) : "new"}" class="wish-form">
      <div class="form-row"><label>Item<input name="name" required maxlength="120" value="${w ? esc(w.name) : ""}" placeholder="e.g. a new board game"></label>
        <label>Price (£)<input name="price" type="number" min="0" max="100000" step="0.01" required value="${w ? w.price : ""}"></label></div>
      <label>Link (optional)<input name="url" type="url" maxlength="500" value="${w ? esc(w.url || "") : ""}" placeholder="https://"></label>
      <label>Notes (optional)<input name="notes" maxlength="300" value="${w ? esc(w.notes || "") : ""}"></label>
      <div style="display:flex;gap:6px"><button class="btn small-btn">${w ? "Save" : "Add to wish list"}</button>${w ? '<button type="button" class="btn ghost small-btn" data-cancelwish>Cancel</button>' : ""}</div>
    </form>`;
  }

  // shared with hangar.js
  const api = { getPlayer: () => player, save, toast };

  return { load, renderDeck, renderCerts, renderRewards, api };
})();
