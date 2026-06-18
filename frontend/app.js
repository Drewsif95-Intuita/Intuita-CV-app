// app.js — Internal CV / Career SPA (vanilla JS, API-driven).
// Same shape as the Skills Matrix frontend: MSAL sign-in, an identity-scoped API,
// read-only viewing of team members for leads/SLT, and self-only writes.
// Wrapped in an IIFE so top-level names don't collide with auth.js.
(function () {
const { initAuth, signIn, signOut, api } = window.Auth;
const root = document.getElementById("root");
const ENGAGEMENT_TYPES = ["Permanent", "Contract", "Client engagement", "Secondment", "Education", "Other"];

const state = {
  me: null, career: [], industry: [], certs: [], profile: { headline: "", summary: "" },
  team: null, viewing: null, tab: "career", view: "timeline", banner: null,
};

const el = (h) => { const t = document.createElement("template"); t.innerHTML = h.trim(); return t.content.firstElementChild; };
const esc = (s) => (s ?? "").toString().replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pid = () => state.viewing ? state.viewing.personId : (state.me ? state.me.personId : "");
const isViewingOther = () => !!state.viewing;

// -------------------------------------------------- boot
(async function boot() {
  try {
    const acct = await initAuth();
    if (!acct) return renderSignIn();
    await loadAll();
  } catch (e) { renderError(e); }
})();

function renderSignIn() {
  root.innerHTML = "";
  root.appendChild(el(`
    <div class="signin-screen"><div class="signin-card">
      <div class="fsp-logo">FSP<span class="dot"></span></div>
      <h1>Internal CV</h1>
      <p>Sign in with your FSP account to build and review your experience — roles and client engagements, at FSP and before.</p>
      <button class="btn btn-primary" id="signinBtn">Sign in with Microsoft</button>
    </div></div>`));
  document.getElementById("signinBtn").onclick = signIn;
}

function renderNoRecord() {
  root.innerHTML = "";
  root.appendChild(el(`
    <div class="signin-screen"><div class="signin-card">
      <h1>We couldn't find your record</h1>
      <p>Your sign-in didn't match a record in the directory. Please contact the practice administrator so your details can be reconciled.</p>
      <button class="btn btn-ghost" id="out">Sign out</button>
    </div></div>`));
  document.getElementById("out").onclick = signOut;
}

function renderError(e) {
  root.innerHTML = "";
  root.appendChild(el(`<div class="app"><div class="banner banner-err">Something went wrong: ${esc(e.message)}</div>
    <button class="btn btn-ghost" id="retry">Retry</button></div>`));
  document.getElementById("retry").onclick = () => location.reload();
}

async function loadAll() {
  root.innerHTML = `<div class="loading-full"><span class="spinner"></span></div>`;
  try {
    const q = state.viewing ? `?personId=${encodeURIComponent(state.viewing.personId)}` : "";
    const [me, career, industry, certs, profile] = await Promise.all([
      api("/me"), api(`/career${q}`), api(`/industry${q}`), api(`/certifications${q}`), api(`/profile${q}`),
    ]);
    state.me = me; state.career = sortCareer(career); state.industry = industry;
    state.certs = certs; state.profile = profile || { headline: "", summary: "" };
    if (state.team === null && me.scopeMode !== "self") {
      try { state.team = (await api("/team")).people; } catch { state.team = []; }
    } else if (me.scopeMode === "self") { state.team = []; }
    render();
  } catch (e) {
    if (e.status === 404 || /couldn't find|not found/i.test(e.message)) return renderNoRecord();
    renderError(e);
  }
}

// -------------------------------------------------- helpers (read PascalCase SP fields)
function sortCareer(rows) {
  return [...rows].sort((a, b) =>
    (truthy(b.IsCurrent) - truthy(a.IsCurrent)) || (b.StartDate || "").localeCompare(a.StartDate || ""));
}
function truthy(v) { return v === true || String(v).toLowerCase() === "true" || v === 1; }
function fmtMonth(s) { if (!s) return ""; const [y, m] = s.split("-"); const M = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]; return m ? `${M[(+m) - 1]} ${y}` : y; }
function fmtRange(c) { const s = fmtMonth(c.StartDate); const e = truthy(c.IsCurrent) ? "Present" : fmtMonth(c.EndDate); return e ? `${s} – ${e}` : s; }
function duration(c) {
  if (!c.StartDate) return "";
  const [sy, sm] = c.StartDate.split("-").map(Number);
  let ey, em;
  if (truthy(c.IsCurrent) || !c.EndDate) { const d = new Date(); ey = d.getFullYear(); em = d.getMonth() + 1; }
  else { [ey, em] = c.EndDate.split("-").map(Number); }
  let months = (ey - sy) * 12 + (em - (sm || 1)); if (months < 0) months = 0;
  const y = Math.floor(months / 12), m = months % 12;
  return [y ? `${y} yr${y > 1 ? "s" : ""}` : "", m ? `${m} mo` : ""].filter(Boolean).join(" ") || "<1 mo";
}

// -------------------------------------------------- main render
function render() {
  root.innerHTML = "";
  const app = el(`<div class="app"></div>`);
  app.appendChild(topbar());
  app.appendChild(hero());
  app.appendChild(tabs());
  app.appendChild(el(`<div id="bodyHost"></div>`));
  root.appendChild(app);
  root.appendChild(el(`<div class="toast" id="toast"><span class="tick">✓</span><span id="toastMsg"></span></div>`));
  renderBody();
}

function topbar() {
  const t = el(`
    <div class="topbar">
      <div class="brand">
        <div class="fsp-logo">FSP<span class="dot"></span></div>
        <div class="brand-text"><h1>Internal CV</h1><div class="sub">FSP · ${esc(state.me.businessArea || "Data & AI")}</div></div>
      </div>
      <div class="pillrow">
        <div id="teamPicker"></div>
        <div class="who"><span class="lbl">Signed in</span>
          <span style="font-weight:600">${esc(state.me.name)}</span></div>
        <button class="btn btn-ghost" id="signoutBtn" style="padding:8px 14px">Sign out</button>
      </div>
    </div>`);
  t.querySelector("#signoutBtn").onclick = signOut;
  if (state.team && state.team.length) {
    const picker = el(`<div class="who" style="padding-right:14px">
      <span class="lbl">${state.me.scopeMode === "all" ? "View anyone" : "View team"}</span>
      <select id="teamSel">
        <option value="">— my CV —</option>
        ${state.team.map(p => `<option value="${esc(p.personId)}" ${state.viewing && state.viewing.personId === p.personId ? "selected" : ""}>${esc(p.name)} · ${esc(p.businessArea || p.team || "")}</option>`).join("")}
      </select></div>`);
    picker.querySelector("#teamSel").onchange = (e) => {
      const v = e.target.value;
      if (!v) state.viewing = null;
      else { const p = state.team.find(x => x.personId === v); state.viewing = { personId: v, name: p.name }; }
      loadAll();
    };
    t.querySelector("#teamPicker").appendChild(picker);
  }
  return t;
}

function hero() {
  const m = state.me;
  const name = state.viewing ? state.viewing.name : m.name;
  const init = name.split(/\s+/).slice(0, 2).map(w => w[0]).join("").toUpperCase();
  const cur = state.career.find(c => truthy(c.IsCurrent));
  const totalYears = state.career.reduce((a, c) => {
    const d = duration(c); const ym = d.match(/(\d+)\s*yr/); const mo = d.match(/(\d+)\s*mo/);
    return a + (ym ? +ym[1] : 0) + (mo ? (+mo[1]) / 12 : 0);
  }, 0);
  const roleLabel = isViewingOther()
    ? `<span class="teamchip" style="background:var(--amber-soft);color:var(--amber);border-color:#cfe0df">VIEWING · READ-ONLY</span>`
    : (m.businessArea ? `<span class="teamchip">AREA · ${esc(m.businessArea)}</span>` : "");
  return el(`
    <div class="hero">
      <div class="idcard">
        <div class="avatar">${esc(init)}</div>
        <h2>${esc(name)}</h2>
        <div class="role">${esc(cur ? cur.RoleTitle : "Consultant")}${cur ? ` · ${esc(cur.Organisation)}` : ""}</div>
        ${roleLabel}
      </div>
      <div class="statgrid">
        <div class="stat"><div class="n">${state.career.length}</div><div class="k">Positions</div><div class="meta">on record</div></div>
        <div class="stat"><div class="n">~${totalYears.toFixed(0)}</div><div class="k">Years experience</div><div class="meta">summed across roles</div></div>
        <div class="stat"><div class="n">${state.industry.length}</div><div class="k">Industries</div><div class="meta">from skills matrix</div></div>
        <div class="stat"><div class="n">${state.certs.length}</div><div class="k">Certifications</div><div class="meta">active</div></div>
      </div>
    </div>`);
}

function tabs() {
  const defs = [["career", "Career / CV", state.career.length],
                ["industry", "Industry Experience", state.industry.length]];
  const t = el(`<div class="tabs" role="tablist"></div>`);
  defs.forEach(([id, label, n]) => {
    const b = el(`<button class="tab" role="tab" aria-selected="${state.tab === id}">${label} <span class="badge">${n}</span></button>`);
    b.onclick = () => { state.tab = id; render(); };
    t.appendChild(b);
  });
  return t;
}

function renderBody() {
  const host = document.getElementById("bodyHost"); if (!host) return; host.innerHTML = "";
  if (state.banner) { host.appendChild(el(`<div class="banner banner-${state.banner.kind}">${esc(state.banner.text)}</div>`)); state.banner = null; }
  host.appendChild(state.tab === "career" ? careerBody() : industryBody());
}

// ---------------- Career / CV ----------------
function careerBody() {
  const wrap = el(`<div></div>`);
  const nav = el(`
    <div class="subnav">
      <div class="segtabs">
        <button data-v="timeline" aria-selected="${state.view === "timeline"}">Timeline</button>
        <button data-v="cv" aria-selected="${state.view === "cv"}">CV view</button>
      </div>
      <span style="flex:1"></span>
      ${state.view === "timeline" && !isViewingOther() ? `<button class="crud-add" id="addExp">+ Add experience</button>` : ""}
      ${state.view === "cv" ? `<button class="btn btn-ghost" id="printCv">Print / export CV</button>` : ""}
    </div>`);
  nav.querySelectorAll(".segtabs button").forEach(b => b.onclick = () => { state.view = b.dataset.v; renderBody(); });
  const add = nav.querySelector("#addExp"); if (add) add.onclick = () => openExperienceForm();
  const pr = nav.querySelector("#printCv"); if (pr) pr.onclick = () => window.print();
  wrap.appendChild(nav);
  wrap.appendChild(state.view === "timeline" ? timelineView() : cvView());
  return wrap;
}

function timelineView() {
  if (!state.career.length) {
    return el(`<div class="empty"><b>No experience recorded yet</b>${isViewingOther() ? "This person hasn't added any experience." : "Add your roles and client engagements — companies you've already listed in the skills matrix appear as suggestions."}</div>`);
  }
  const tl = el(`<div class="timeline"></div>`);
  state.career.forEach(c => {
    const cur = truthy(c.IsCurrent);
    const item = el(`<div class="tl-item ${cur ? "current" : ""}">
      <div class="tl-node"></div>
      <div class="tl-card">
        <div class="tl-top">
          <div class="tl-headings">
            <div class="tl-role">${esc(c.RoleTitle)}</div>
            <div class="tl-org">${esc(c.Organisation)}</div>
          </div>
          <div class="tl-dates">${esc(fmtRange(c))}<span class="tl-dur">${esc(duration(c))}</span></div>
        </div>
        <div class="tl-chips">
          ${truthy(c.WithinIntuita) ? `<span class="chip-tag tag-y">Within FSP</span>` : `<span class="chip-tag tag-n">Prior to FSP</span>`}
          ${c.EngagementType ? `<span class="chip-tag tag-type">${esc(c.EngagementType)}</span>` : ""}
          ${c.Industry ? `<span class="chip-tag tag-ind">${esc(c.Industry)}</span>` : ""}
          <span class="src-pill src-${c.Source === "app" ? "app" : "curated"}">${c.Source === "app" ? "app" : "curated"}</span>
        </div>
        ${c.Summary ? `<div class="tl-summary">${esc(c.Summary)}</div>` : ""}
        ${c.SkillsUsed ? `<div class="tl-skills"><b>Skills / tech</b> &nbsp;${esc(c.SkillsUsed)}</div>` : ""}
        ${isViewingOther() ? "" : `<div class="tl-actions"><button class="edit">Edit</button><button class="del">Remove</button></div>`}
      </div>
    </div>`);
    if (!isViewingOther()) {
      item.querySelector(".edit").onclick = () => openExperienceForm(c);
      item.querySelector(".del").onclick = () => removeExperience(c);
    }
    tl.appendChild(item);
  });
  return tl;
}

function cvView() {
  const m = state.me;
  const name = state.viewing ? state.viewing.name : m.name;
  const inds = [...state.industry].sort((a, b) => (b.Years || 0) - (a.Years || 0));
  const cur = state.career.find(c => truthy(c.IsCurrent));
  const wrap = el(`<div></div>`);
  wrap.appendChild(el(`<div class="cv-toolbar"><span class="hint">${isViewingOther() ? "Read-only CV for a team member." : "Generated from your career, industry and certification records. Click the summary to edit."}</span></div>`));
  const sheet = el(`<div class="cv-sheet">
    <div class="cv-head">
      <div>
        <div class="cv-name">${esc(name)}</div>
        <div class="cv-title">${esc(cur ? cur.RoleTitle : (state.profile.headline || "Consultant"))} · ${esc(m.company || "FSP")}</div>
      </div>
      <div class="cv-meta">${esc(m.businessArea || "")}<br>${esc(m.team || "")}<br>${esc(m.location || "")}</div>
    </div>
    <div class="cv-summary" id="cvSummary" title="${isViewingOther() ? "" : "Click to edit"}">${esc(state.profile.summary) || (isViewingOther() ? "" : "Click to add a professional summary…")}</div>

    <div class="cv-section">
      <h3>Experience</h3>
      ${state.career.map(c => `
        <div class="cv-job">
          <div class="cv-job-top">
            <div class="cv-job-role">${esc(c.RoleTitle)} <span class="at">· ${esc(c.Organisation)}</span></div>
            <div class="cv-job-dates">${esc(fmtRange(c))}</div>
          </div>
          <div class="cv-job-sub">${esc(c.EngagementType || "")}${c.Industry ? ` · ${esc(c.Industry)}` : ""}${truthy(c.WithinIntuita) ? " · Within FSP" : ""}</div>
          ${c.Summary ? `<div class="cv-job-sum">${esc(c.Summary)}</div>` : ""}
        </div>`).join("") || `<div style="color:var(--faint);font-size:13.5px">No experience recorded.</div>`}
    </div>

    <div class="cv-section"><div class="cv-cols">
      <div>
        <h3>Industry coverage</h3>
        <ul class="cv-list">
          ${inds.map(r => `<li><span class="lead">${esc(r.Industry)}<div class="sub">${esc(r.Companies || "—")}</div></span><span class="sub">${r.Years ? `${r.Years} yr${r.Years > 1 ? "s" : ""}` : ""}</span></li>`).join("") || `<li class="sub">None recorded.</li>`}
        </ul>
      </div>
      <div>
        <h3>Certifications</h3>
        <ul class="cv-list">
          ${state.certs.map(r => `<li><span class="lead">${esc(r.Certification)}<div class="sub">${esc(r.CertifyingBody || "")}</div></span><span class="sub">${esc(fmtMonth(r.DateAchieved))}</span></li>`).join("") || `<li class="sub">None recorded.</li>`}
        </ul>
      </div>
    </div></div>
  </div>`);
  if (!isViewingOther()) {
    const sumEl = sheet.querySelector("#cvSummary");
    sumEl.onclick = () => {
      const ta = el(`<textarea style="width:100%;font-family:inherit;font-size:14.5px;line-height:1.6;border:1px solid var(--accent);border-radius:9px;padding:10px 13px;min-height:84px">${esc(state.profile.summary || "")}</textarea>`);
      sumEl.replaceWith(ta); ta.focus();
      ta.onblur = async () => {
        const text = ta.value.trim();
        try {
          await api("/profile", { method: "PUT", body: { headline: state.profile.headline || "", summary: text } });
          state.profile.summary = text; renderBody(); toast("Summary updated");
        } catch (e) { state.banner = { kind: "err", text: e.message }; renderBody(); }
      };
    };
  }
  wrap.appendChild(sheet);
  return wrap;
}

// ---------------- Industry tab (the linked list, read view) ----------------
function industryBody() {
  const wrap = el(`<div></div>`);
  wrap.appendChild(el(`<div class="linknote">This is the existing <code>IndustryExperience</code> list from the skills matrix. The Career module links to it: when you add experience, the <b>Organisation</b> field suggests these companies and carries the industry across. Edit industries in the skills matrix; they're read-only here.</div>`));
  const panel = el(`<div class="panel"><table class="tbl"><thead><tr><th>Industry</th><th>Company / client</th><th>Years</th><th>Projects</th><th>Status</th></tr></thead><tbody></tbody></table></div>`);
  const tb = panel.querySelector("tbody");
  if (!state.industry.length) tb.appendChild(el(`<tr><td colspan="5" style="color:var(--faint)">Nothing recorded yet.</td></tr>`));
  state.industry.forEach(r => tb.appendChild(el(`<tr>
    <td><b>${esc(r.Industry)}</b></td><td>${esc(r.Companies || "—")}</td>
    <td>${r.Years ?? "—"}</td><td>${r.Projects ?? "—"}</td>
    <td>${truthy(r.WithinIntuita) ? `<span class="chip-tag tag-y">Within FSP</span>` : `<span class="chip-tag tag-n">Prior</span>`} <span class="src-pill src-${r.Source === "app" ? "app" : "curated"}">${r.Source === "app" ? "app" : "curated"}</span></td>
  </tr>`)));
  wrap.appendChild(panel);
  return wrap;
}

// ---------------- add / edit experience (the linkage lives here) ----------------
async function openExperienceForm(existing) {
  let known = [];
  try { known = await api(`/industry/companies`); } catch { known = []; }
  const companyToIndustry = {}; known.forEach(k => companyToIndustry[k.company.toLowerCase()] = k.industry);
  const industries = [...new Set([...state.industry.map(r => r.Industry), ...known.map(k => k.industry)].filter(Boolean))].sort();
  const e = existing || {};

  const m = el(`<div class="modal-bg"><div class="modal">
    <header><h3>${existing ? "Edit experience" : "Add experience"}</h3><button class="close">×</button></header>
    <div class="body">
      <datalist id="orgOptions">${known.map(k => `<option value="${esc(k.company)}">${esc(k.industry)}</option>`).join("")}</datalist>
      <datalist id="indOptions">${industries.map(i => `<option value="${esc(i)}"></option>`).join("")}</datalist>

      <div class="field"><label>Role / title *</label><input id="f_role" value="${esc(e.RoleTitle || "")}" placeholder="e.g. Principal Consultant"></div>
      <div class="field">
        <label>Organisation / client *</label>
        <input id="f_org" list="orgOptions" value="${esc(e.Organisation || "")}" placeholder="Start typing — your skills-matrix companies appear here">
        <div class="field-help link">${known.length ? `${known.length} compan${known.length > 1 ? "ies" : "y"} from your Industry Experience available.` : "No companies on file yet — type a new one."}</div>
        <div id="newOrgBox"></div>
      </div>
      <div class="field-row">
        <div class="field"><label>Industry</label><input id="f_industry" list="indOptions" value="${esc(e.Industry || "")}" placeholder="Auto-fills from the company"></div>
        <div class="field"><label>Engagement type</label><select id="f_type"><option value=""></option>${ENGAGEMENT_TYPES.map(t => `<option ${e.EngagementType === t ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      </div>
      <div class="field-row">
        <div class="field"><label>Start (YYYY-MM) *</label><input id="f_start" value="${esc(e.StartDate || "")}" placeholder="2022-01"></div>
        <div class="field"><label>End (YYYY-MM)</label><input id="f_end" value="${esc(e.EndDate || "")}" placeholder="leave blank if current"></div>
      </div>
      <div class="field-row">
        <div class="field"><label>Current role?</label><select id="f_current"><option value="false" ${!truthy(e.IsCurrent) ? "selected" : ""}>No</option><option value="true" ${truthy(e.IsCurrent) ? "selected" : ""}>Yes</option></select></div>
        <div class="field"><label>Within FSP?</label><select id="f_intuita"><option value="false" ${!truthy(e.WithinIntuita) ? "selected" : ""}>No (prior employer)</option><option value="true" ${truthy(e.WithinIntuita) ? "selected" : ""}>Yes</option></select></div>
      </div>
      <div class="field"><label>What you did</label><textarea id="f_summary" placeholder="Responsibilities, delivery, outcomes…">${esc(e.Summary || "")}</textarea></div>
      <div class="field"><label>Skills / tech used</label><input id="f_skills" value="${esc(e.SkillsUsed || "")}" placeholder="e.g. Power BI, DAX, Python"></div>

      <div id="formBanner"></div>
      <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:8px">
        <button class="btn btn-ghost" id="cancel">Cancel</button>
        <button class="btn btn-primary" id="save">Save</button>
      </div>
    </div></div></div>`);

  const close = () => m.remove();
  m.querySelector(".close").onclick = close; m.querySelector("#cancel").onclick = close;
  m.onclick = (ev) => { if (ev.target === m) close(); };

  const orgInput = m.querySelector("#f_org");
  const indInput = m.querySelector("#f_industry");
  const newOrgBox = m.querySelector("#newOrgBox");
  const reactToOrg = () => {
    const v = orgInput.value.trim();
    const match = companyToIndustry[v.toLowerCase()];
    if (match) { if (!indInput.value.trim()) indInput.value = match; newOrgBox.innerHTML = ""; }
    else if (v) {
      newOrgBox.innerHTML = `<div class="checkrow"><input type="checkbox" id="f_pushIndustry"><label><b>“${esc(v)}”</b> isn't in your Industry Experience yet. Tick to add it there too on save, so both stay in step.</label></div>`;
    } else { newOrgBox.innerHTML = ""; }
  };
  orgInput.oninput = reactToOrg; orgInput.onchange = reactToOrg; reactToOrg();

  m.querySelector("#save").onclick = async () => {
    const role = m.querySelector("#f_role").value.trim();
    const org = orgInput.value.trim();
    const start = m.querySelector("#f_start").value.trim();
    const banner = m.querySelector("#formBanner");
    if (!role || !org || !start) { banner.innerHTML = `<div class="banner banner-err">Role, organisation and start date are required.</div>`; return; }
    const isCurrent = m.querySelector("#f_current").value === "true";
    const body = {
      roleTitle: role, organisation: org, industry: indInput.value.trim(),
      engagementType: m.querySelector("#f_type").value,
      withinIntuita: m.querySelector("#f_intuita").value === "true",
      startDate: start, endDate: isCurrent ? "" : m.querySelector("#f_end").value.trim(), isCurrent,
      summary: m.querySelector("#f_summary").value.trim(), skillsUsed: m.querySelector("#f_skills").value.trim(),
    };
    const push = m.querySelector("#f_pushIndustry");
    const btn = m.querySelector("#save"); btn.disabled = true; btn.innerHTML = `<span class="spinner"></span>`;
    try {
      if (push && push.checked && body.industry) {
        await api("/industry", { method: "POST", body: { industry: body.industry, companies: org, withinIntuita: body.withinIntuita } });
      }
      if (existing) await api(`/career/${existing.id}`, { method: "PATCH", body });
      else await api("/career", { method: "POST", body });
      close(); await loadAll();
      toast(existing ? "Experience updated" : "Experience added");
    } catch (err) {
      banner.innerHTML = `<div class="banner banner-err">${esc(err.message)}</div>`;
      btn.disabled = false; btn.textContent = "Save";
    }
  };

  document.body.appendChild(m);
}

async function removeExperience(c) {
  if (!confirm(`Remove "${c.RoleTitle} · ${c.Organisation}"? It will be hidden but kept in history (soft delete).`)) return;
  try { await api(`/career/${c.id}`, { method: "DELETE" }); await loadAll(); toast("Removed"); }
  catch (e) { state.banner = { kind: "err", text: e.message }; renderBody(); }
}

function toast(msg) {
  const t = document.getElementById("toast"); if (!t) return;
  document.getElementById("toastMsg").textContent = msg;
  t.classList.add("show"); clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove("show"), 2600);
}
})();
