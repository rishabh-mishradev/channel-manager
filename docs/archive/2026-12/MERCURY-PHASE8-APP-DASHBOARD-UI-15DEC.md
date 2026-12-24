# Mercury Phase 8 app dashboard UI draft — 15 Dec 2026

## Gap (asal code se verify)
- `pipeline/nightly_pack.py` pack mein `analyticsLearning` + `researchBriefs` deta hai (batch 13, flag `RESEARCH_LOOP_ENABLED` default OFF).
- `app.js` seed/migrate/import teeno jagah ye fields gayab hain — pack import par data gir jata hai, Analysis tab mein kamiyan/sudhaar/competitor research dikhta hi nahi. Owner ko output dikhai nahi deta, backend hisaab bekaar pada hai.
- Novelty dashboard UI draft alag hai; ye Phase 8 learning UI hai, duplicate nahi. Legacy archive nahi chhua.

## Mercury rounds (low, max 65536, ek samay par ek call)
- Round 1: 25,836 token. Dhaancha sahi, chook pakdi: migrate ko db-mutate samjha (asal return-object literal hai), `renderAnalysis` anchor mein `postedList()` invent, apna helper `renderDashboard` naam rakha jo asal home-screen function ko overwrite karta, `ci.views`/median bina esc (string XSS), groups par cap nahi, `data_gaps` object par `[object Object]`, brief experiments/own weaknesses gayab, competitor `copy_risk` string ko boolean samjha.
- Corrected round: 25,379 token, REJECT scope-regression — `esc`/`_objs` dobara define, `sanitizeImport` invent field-naam, `nightlyAnalyticsCard` poora badal diya, shape invent.
- Final code Muse splice hai, Mercury ka nahi — jhootha credit nahi.

## Patch 1 — seed (nightlyPostingPlans line ke baad)
```js
 nightlyAnalyticsLearning:null, nightlyResearchBriefs:{},
```

## Patch 2 — migrate literal (`nightlyPostingPlans:_objs(d.nightlyPostingPlans),` ke baad)
```js
 nightlyAnalyticsLearning:(d.nightlyAnalyticsLearning&&typeof d.nightlyAnalyticsLearning==="object"&&!Array.isArray(d.nightlyAnalyticsLearning))?d.nightlyAnalyticsLearning:null,
 nightlyResearchBriefs:(d.nightlyResearchBriefs&&typeof d.nightlyResearchBriefs==="object"&&!Array.isArray(d.nightlyResearchBriefs))?d.nightlyResearchBriefs:{},
```

## Patch 3 — pack import (`if(pack.posting) db.nightlyPosting=pack.posting;` ke baad)
Galat shape par purana db data nahi udta.
```js
 if(pack.analyticsLearning&&typeof pack.analyticsLearning==="object"&&!Array.isArray(pack.analyticsLearning)&&typeof pack.analyticsLearning.enabled==="boolean") db.nightlyAnalyticsLearning=pack.analyticsLearning;
 if(pack.researchBriefs&&typeof pack.researchBriefs==="object"&&!Array.isArray(pack.researchBriefs)&&Object.keys(pack.researchBriefs).every(k=>["snap","ramtech","editing"].includes(k)&&pack.researchBriefs[k]&&typeof pack.researchBriefs[k]==="object"&&!Array.isArray(pack.researchBriefs[k]))) db.nightlyResearchBriefs=pack.researchBriefs;
```

## Patch 4 — learning card (`function nightlyAnalyticsCard(){` se pehle)
```js
/* Phase 8 learning card — read-only. Backend pack ke analyticsLearning +
   researchBriefs dikhata hai; approve/post button kabhi nahi, missing
   metric par "data nahi" (nakli zero nahi), views/reach alag. */
const _learnObj = v => (v && typeof v === "object" && !Array.isArray(v)) ? v : null;
const _learnNum = v => (typeof v === "number" && Number.isFinite(v)) ? v : null;
const _learnNumText = v => { const n = _learnNum(v); return n === null ? "data nahi" : esc(n); };
const _learnMedian = g => _learnNumText(_learnObj(g) ? g.median : null);
function _learnCapped(list, render) {
  const rows = (Array.isArray(list) ? list : []).filter(x => _learnObj(x));
  let h = rows.slice(0, 5).map(render).join("");
  if (rows.length > 5) h += `<div class="meta">… aur ${rows.length - 5} aur</div>`;
  return h;
}
function learningGroupHTML(title, groups) {
  const g = _learnObj(groups); if (!g) return "";
  const keys = Object.keys(g).filter(k => k !== "__proto__" && k !== "constructor" && _learnObj(g[k]));
  if (!keys.length) return "";
  let h = `<div class="meta"><b>${esc(title)}</b></div>`;
  h += keys.slice(0, 5).map(k => {
    const e = g[k];
    return `<div class="meta">${esc(k)}: posts ${_learnNumText(e.posts)} • confidence ${esc(e.confidence || "data nahi")} • views median ${_learnMedian(e.views)} • reach median ${_learnMedian(e.reach)}</div>`;
  }).join("");
  if (keys.length > 5) h += `<div class="meta">… aur ${keys.length - 5} aur</div>`;
  return h;
}
function learningDashboardHTML(dash) {
  const d = _learnObj(dash); if (!d) return `<div class="meta">Dashboard data abhi nahi aaya.</div>`;
  let h = `<div class="meta">Total posts: ${_learnNumText(d.total_posts)} • Snapshots: ${_learnNumText(d.stale_snapshots)} stale / ${_learnNumText(d.snapshots)} kul</div>`;
  h += learningGroupHTML("Channel", d.channels);
  h += learningGroupHTML("Format", d.formats);
  h += learningGroupHTML("Hook", d.hooks);
  const weak = _learnCapped(d.weaknesses, w =>
    `<div class="meta">Kami: <b>${esc(w.code || "data nahi")}</b> • confidence ${esc(w.confidence || "data nahi")} • sudhaar: ${esc(w.suggested_fix || "data nahi")} • IDEA_ONLY</div>`);
  if (weak) h += `<div class="meta"><b>Kamiyan</b></div>` + weak;
  const exp = _learnCapped(d.experiments, e =>
    `<div class="meta">Experiment: ${esc(e.variable || "data nahi")} — ${esc(e.change || "data nahi")} • IDEA_ONLY • owner approval + novelty check lazmi</div>`);
  if (exp) h += `<div class="meta"><b>Agli video sudhaar</b></div>` + exp;
  const comp = _learnCapped(d.competitor_inputs, c =>
    `<div class="meta">Competitor: ${esc(c.title || "data nahi")} (${esc(c.source || "data nahi")}) • views ${_learnNumText(c.views)}${c.technique_only === true ? " • sirf technique seekho" : ""}${typeof c.copy_risk === "string" && c.copy_risk ? " • " + esc(c.copy_risk) : ""}</div>`);
  if (comp) h += `<div class="meta"><b>Competitor research</b></div>` + comp;
  if (typeof d.note === "string" && d.note) h += `<div class="meta">${esc(d.note)}</div>`;
  return h;
}
function learningBriefHTML(channel, brief) {
  const b = _learnObj(brief); if (!b) return "";
  const name = (CHANNELS[channel] && CHANNELS[channel].name) || channel;
  let h = `<div class="meta"><b>${esc(name)} research</b>${b.generated_on ? " • " + esc(b.generated_on) : ""}</div>`;
  const gaps = (Array.isArray(b.data_gaps) ? b.data_gaps : []).filter(x => typeof x === "string" && x);
  if (gaps.length) h += `<div class="meta">Data gaps: ${gaps.slice(0, 5).map(esc).join(", ")}${gaps.length > 5 ? ` … aur ${gaps.length - 5} aur` : ""}</div>`;
  const ol = _learnObj(b.own_lessons);
  if (ol) {
    h += `<div class="meta">Apna data: sample ${_learnNumText(ol.sample_size)} • enough data: ${ol.enough_data === true ? "haan" : ol.enough_data === false ? "nahi — daava nahi" : "data nahi"}</div>`;
    const weak = _learnCapped(ol.weaknesses, w =>
      `<div class="meta">Kami: ${esc(w.signal || w.code || "data nahi")} • median ${_learnNumText(w.median)} • sample ${_learnNumText(w.sample_size)}</div>`);
    if (weak) h += weak;
  }
  const exp = _learnCapped(b.experiments, e =>
    `<div class="meta">Experiment: ${esc(e.primary_variable || e.variable || "data nahi")} — ${esc(e.change || "data nahi")} • IDEA_ONLY</div>`);
  if (exp) h += exp;
  const cand = _learnCapped(b.topic_candidates, t =>
    `<div class="meta">Topic idea: <b>${esc(t.topic || "data nahi")}</b> • ${esc(t.why || "")} • confidence ${_learnNumText(t.confidence)}${t.copy_risk === true ? " • copy risk — mat copy karo" : ""} • IDEA_ONLY</div>`);
  if (cand) h += cand;
  return h;
}
function learningCard(state) {
  const s = _learnObj(state) || _learnObj(typeof db !== "undefined" ? db : null);
  if (!s) return "";
  const al = _learnObj(s.nightlyAnalyticsLearning);
  const rb = _learnObj(s.nightlyResearchBriefs);
  const briefKeys = rb ? ["snap", "ramtech", "editing"].filter(k => _learnObj(rb[k])) : [];
  if (!al && !briefKeys.length) return "";
  let h = `<div class="card"><h3>Seekh aur sudhaar (backend)</h3>`;
  if (al) {
    if (al.enabled === false) h += `<div class="meta">${esc(al.note || "Research loop abhi band hai.")}</div>`;
    else if (typeof al.error === "string" && al.error) h += `<div class="meta">Learning data nahi aaya: ${esc(al.error)}</div>`;
    else if (al.enabled === true) h += learningDashboardHTML(al.dashboard);
    else h += `<div class="meta">Learning data abhi nahi aaya.</div>`;
  }
  h += briefKeys.map(k => learningBriefHTML(k, rb[k])).join("");
  h += `<div class="meta">Ye sirf idea hai — posting isse kabhi nahi khulti.</div></div>`;
  return h;
}
```

## Patch 5 — renderAnalysis anchor
`nightlyAnalyticsCard() + (list.length` ko `nightlyAnalyticsCard() + learningCard() + (list.length` karo. `deploy/app.js` par paanchon patch dohrana hai, dono identical rakho.

## Test (offline, asal run)
- /tmp copy par paanchon splice, `node --check` SYNTAX_OK.
- Probe 15/15 PASS: khaali/null safe, disabled/error esc, null median "data nahi", asal 0 median 0, string-median/NaN XSS band, IDEA_ONLY + owner approval, competitor technique/copy chetaavni, button/onclick/inline-style nahi, group cap ginati, brief data-gaps object skip, topic esc, copy-risk, prototype keys nahi.
- Asal pipeline apply NAHI kiya (Phase 9 apply batch chal raha hai). Browser Analysis tab jaanch NOT VERIFIED.

## Apply-ready
Haan draft ke roop mein, shart: Phase 9 batch ke baad asal app.js dobara padh kar splice + deploy/app.js dohrana + JS suite + browser Analysis jaanch. Flag OFF par card sirf band-note dikhayega; asal data tabhi jab Rishabh `RESEARCH_LOOP_ENABLED=1` kare — ye faisla uska hai, draft flag nahi kholta. Threshold/asal data NOT VERIFIED.

## Agla gap
Phase 9 apply ke baad iska + media/audio novelty + SEV/MED-LOW + novelty-UI apply lane, ya agla untouched gap. Kuch post/deploy/push/network/secrets/migration nahi, posting taale band.
