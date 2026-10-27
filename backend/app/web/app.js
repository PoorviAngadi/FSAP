/* ScamCheck Belagavi — single-page UI for the FSAP API. No build step. */
"use strict";

const API = "/api/v1";
const view = document.getElementById("view");
const LEVELS = ["Low", "Medium", "High", "Critical"];
const LEVEL_COLOR = { Low: "var(--low)", Medium: "var(--med)", High: "var(--high)", Critical: "var(--crit)" };

// ------------------------------------------------------------------ storage (may be blocked)
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* ignore */ } },
};
let session = (() => { try { return JSON.parse(store.get("fsap_session") || "null"); } catch { return null; } })();
const isStaff = () => session && session.user && session.user.role !== "reporter";
const isAdmin = () => session && ["admin", "superadmin"].includes(session.user.role);

// ------------------------------------------------------------------ DOM helper (text is always escaped)
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const badge = (lvl) => h("span", { class: `badge ${lvl}` }, lvl || "—");
const fmtDate = (s) => (s ? new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—");
const errBox = (e) => h("div", { class: "err", role: "alert" }, e.message || String(e));
const okBox = (t) => h("div", { class: "ok", role: "status" }, t);
function mount(...nodes) {
  view.replaceChildren(...nodes.flat(Infinity).filter((n) => n != null && n !== false));
  view.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
function loading() { mount(h("p", { class: "muted" }, "Loading…")); }

// ------------------------------------------------------------------ API
async function api(path, { method = "GET", json, form, raw } = {}) {
  const headers = {};
  if (session) headers.Authorization = `Bearer ${session.token}`;
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (form) body = form;
  const res = await fetch(API + path, { method, headers, body });
  if (res.status === 401 && session) { logout(); location.hash = "#/staff/login"; throw new Error("Session expired. Please log in again."); }
  if (res.status === 403 && session && location.hash !== "#/staff/security") {
    const d = await res.clone().json().catch(() => ({}));
    if (d.detail === "mfa_setup_required") { location.hash = "#/staff/security"; throw new Error("Set up two-factor authentication to continue."); }
  }
  if (raw) { if (!res.ok) throw new Error(`Request failed (${res.status})`); return res; }
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(Array.isArray(d) ? d.map((x) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join("; ") : d || `Request failed (${res.status})`);
  }
  return data;
}
async function busy(btn, fn) {
  btn.disabled = true;
  try { return await fn(); } finally { btn.disabled = false; }
}
function logout() { session = null; store.set("fsap_session", null); renderNav(); }

// ------------------------------------------------------------------ nav + router
const PUBLIC_NAV = [["#/", "Check a message"], ["#/report", "Report a scam"], ["#/status", "Report status"], ["#/learn", "Learn & alerts"], ["#/search", "Search"]];
const STAFF_NAV = [["#/staff", "Dashboard"], ["#/staff/queue", "Review queue"], ["#/staff/cases", "Cases"], ["#/staff/alerts", "Alerts"], ["#/staff/reports", "Reports"], ["#/staff/sources", "Sources"], ["#/staff/rules", "Rules"]];

function renderNav() {
  const nav = document.getElementById("nav");
  const here = location.hash || "#/";
  const link = ([href, label]) => h("a", { href, class: here === href || (href !== "#/" && href !== "#/staff" && here.startsWith(href)) ? "on" : "" }, label);
  const inStaff = here.startsWith("#/staff") && here !== "#/staff/login";
  const items = [];
  if (isStaff() && inStaff) {
    items.push(...STAFF_NAV.map(link));
    if (isAdmin()) items.push(link(["#/staff/users", "Users"]), link(["#/staff/audit", "Audit"]));
    items.push(link(["#/staff/security", "My security"]));
    items.push(h("span", { class: "sep" }), h("a", { href: "#/" }, "Public site"),
      h("a", { href: "#/", onclick: () => logout() }, "Log out"));
  } else {
    items.push(...PUBLIC_NAV.map(link), h("span", { class: "sep" }));
    items.push(isStaff() ? link(["#/staff", "Staff console"]) : link(["#/staff/login", "Staff login"]));
  }
  nav.replaceChildren(...items);
}

const routes = [
  [/^#?\/?$/, pageCheck], [/^#\/report$/, pageReport], [/^#\/status$/, pageStatus],
  [/^#\/learn$/, pageLearn], [/^#\/search$/, pageSearch], [/^#\/staff\/login$/, pageLogin],
  [/^#\/staff$/, staff(pageDashboard)], [/^#\/staff\/queue$/, staff(pageQueue)],
  [/^#\/staff\/item\/(\d+)$/, staff(pageItem)], [/^#\/staff\/cases$/, staff(pageCases)],
  [/^#\/staff\/case\/(\d+)$/, staff(pageCase)], [/^#\/staff\/alerts$/, staff(pageAlerts)],
  [/^#\/staff\/reports$/, staff(pageReports)], [/^#\/staff\/sources$/, staff(pageSources)],
  [/^#\/staff\/rules$/, staff(pageRules)], [/^#\/staff\/audit$/, staff(pageAudit)],
  [/^#\/staff\/users$/, staff(pageUsers)], [/^#\/staff\/security$/, staff(pageSecurity)],
];
function staff(fn) {
  return (...args) => (isStaff() ? fn(...args) : (location.hash = "#/staff/login"));
}
async function route() {
  renderNav();
  const hash = location.hash || "#/";
  for (const [re, fn] of routes) {
    const m = hash.match(re);
    if (m) {
      try { await fn(...m.slice(1)); } catch (e) { mount(errBox(e)); }
      return;
    }
  }
  mount(h("h1", {}, "Page not found"), h("a", { href: "#/" }, "Go home"));
}
window.addEventListener("hashchange", route);

// ================================================================== PUBLIC
function resultCard(r) {
  const lvl = r.risk_level;
  return h("section", { class: `card result ${lvl}`, "aria-live": "polite" },
    h("div", { class: "row spread" },
      h("div", {}, h("div", { class: "muted small" }, "Risk assessment"), h("div", { class: "row" }, h("span", { class: "score" }, Math.round(r.risk_score)), h("span", { class: "muted" }, "/ 100"), badge(lvl))),
      r.category ? h("span", { class: "tag" }, `Looks like: ${r.category.replace("_", " ")}`) : null),
    h("div", { class: "meter" }, h("i", { style: `width:${r.risk_score}%;background:${LEVEL_COLOR[lvl]}` })),
    r.insufficient_information ? h("div", { class: "note" }, "Not enough information for a meaningful check. Paste the full message, link or phone number.") : null,
    r.explanation && r.explanation.length ? [h("h3", {}, "Why"), h("ul", { class: "clean" }, r.explanation.map((x) => h("li", {}, x)))] : h("p", { class: "muted" }, "No known scam indicators found."),
    h("h3", { style: "margin-top:.8rem" }, "What to do"),
    h("ul", { class: "clean" }, (r.safety_actions || []).map((x) => h("li", {}, x))),
    r.entities && r.entities.length ? h("p", { class: "small muted" }, "Found: ", r.entities.map((e) => `${e.type} ${e.value}`).join(" · ")) : null,
    h("p", { class: "small muted" }, r.disclaimer));
}

function pageCheck() {
  const ta = h("textarea", { id: "msg", placeholder: "Paste the suspicious message, job offer or investment pitch here…", required: true, maxlength: 20000 });
  const out = h("div");
  const btn = h("button", { type: "submit" }, "Check risk");
  const form = h("form", {
    onsubmit: async (ev) => {
      ev.preventDefault();
      out.replaceChildren();
      try { out.append(resultCard(await busy(btn, () => api("/analyze", { method: "POST", json: { text: ta.value } })))); out.append(h("p", {}, "Seen this scam? ", h("a", { href: "#/report" }, "Report it"), " so others are warned.")); }
      catch (e) { out.append(errBox(e)); }
    },
  }, h("label", { for: "msg" }, "Message"), ta, h("div", { class: "row", style: "margin-top:.7rem" }, btn, h("span", { class: "muted small" }, "Nothing is stored when you check.")));
  mount(h("h1", {}, "Is this a scam?"), h("p", { class: "lead" }, "Check investment offers, job messages and payment requests before you pay or share anything."), h("div", { class: "card" }, form), out);
}

function pageReport() {
  const f = (name, label, attrs = {}) => [h("label", { for: name }, label), h(attrs.tag || "input", { id: name, name, ...attrs, tag: null })];
  const out = h("div");
  const btn = h("button", { type: "submit" }, "Submit report");
  const form = h("form", {
    onsubmit: async (ev) => {
      ev.preventDefault();
      out.replaceChildren();
      const fd = new FormData(form);
      fd.set("consent", form.consent.checked ? "true" : "false");
      if (!form.files.files.length) fd.delete("files");
      try {
        const r = await busy(btn, () => api("/reports", { method: "POST", form: fd }));
        form.reset();
        out.append(h("div", { class: "card" }, h("h2", { style: "margin-top:0" }, "Report received"), h("p", {}, "Your reference code:"), h("div", { class: "ref" }, r.reference_code),
          h("p", { class: "small muted" }, "Save it to check the status later."),
          r.duplicate_of_earlier_report ? h("div", { class: "note" }, "This matches an earlier report — thank you, repeat reports help investigators.") : null));
        if (r.result && r.result.risk_level) out.append(resultCard(r.result));
        out.scrollIntoView({ behavior: "smooth" });
      } catch (e) { out.append(errBox(e)); }
    },
  },
    f("message", "The message or ad text", { tag: "textarea", placeholder: "Paste exactly what you received" }),
    h("div", { class: "grid g2" },
      h("div", {}, f("platform", "Where did you see it?", { tag: "select" })),
      h("div", {}, f("scam_type", "Type (if known)", { tag: "select" }))),
    h("div", { class: "grid g2" },
      h("div", {}, f("company_name", "Company or person name")), h("div", {}, f("account_handle", "Account / username / channel"))),
    h("div", { class: "grid g2" },
      h("div", {}, f("phones", "Phone numbers (comma separated)")), h("div", {}, f("urls", "Links (comma separated)"))),
    h("div", { class: "grid g2" },
      h("div", {}, f("approx_date", "When (approximate)", { type: "date" })), h("div", {}, f("location", "Your area", { value: "Belagavi" }))),
    f("description", "What happened? (optional)", { tag: "textarea", style: "min-height:80px" }),
    f("files", "Screenshots (PNG/JPG, up to 5 files, 10 MB each)", { type: "file", accept: "image/png,image/jpeg,image/webp,application/pdf", multiple: true }),
    f("contact", "Your email or phone (optional, only if investigators may contact you)"),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "consent", id: "consent", required: true }),
      h("span", {}, "I agree that this report is stored to detect scams and warn others. My contact details are never shown publicly.")),
    h("div", { class: "row", style: "margin-top:.8rem" }, btn));
  form.platform.replaceChildren(...["", "telegram", "instagram", "facebook", "whatsapp", "website", "sms", "call", "other"].map((p) => h("option", { value: p }, p || "Choose…")));
  form.scam_type.replaceChildren(...["", "investment", "job", "loan", "phishing", "giveaway", "impersonation", "other"].map((p) => h("option", { value: p }, p || "Not sure")));
  mount(h("h1", {}, "Report a scam"), h("p", { class: "lead" }, "Give as much as you have: the message, links, numbers and screenshots. Remove your own bank details first."), h("div", { class: "card" }, form), out);
}

function pageStatus() {
  const inp = h("input", { id: "ref", placeholder: "FSAP-1A2B3C4D", required: true });
  const out = h("div");
  const btn = h("button", { type: "submit" }, "Check");
  mount(h("h1", {}, "Report status"), h("div", { class: "card" }, h("form", {
    onsubmit: async (ev) => {
      ev.preventDefault();
      out.replaceChildren();
      try {
        const r = await busy(btn, () => api(`/reports/${encodeURIComponent(inp.value.trim())}`));
        out.append(h("div", { class: "card" }, h("div", { class: "row spread" }, h("span", { class: "ref" }, r.reference_code), r.risk_level ? badge(r.risk_level) : null),
          h("p", {}, "Status: ", h("b", {}, r.status)), h("p", { class: "muted small" }, `Submitted ${fmtDate(r.submitted_at)}`),
          r.explanation && r.explanation.length ? h("ul", { class: "clean" }, r.explanation.map((x) => h("li", {}, x))) : null));
      } catch (e) { out.append(errBox(e)); }
    },
  }, h("label", { for: "ref" }, "Reference code"), h("div", { class: "row" }, inp, btn))), out);
}

async function pageLearn() {
  loading();
  const [aw, al, res] = await Promise.all([api("/awareness"), api("/local-alerts"), api("/resources")]);
  mount(h("h1", {}, "Learn & alerts"), h("p", { class: "lead" }, "Common scams, current warnings for Belagavi, and where to verify or report."),
    h("h2", {}, "Belagavi alerts"),
    al.length ? al.map((a) => h("div", { class: "card" }, h("div", { class: "row spread" }, h("h3", {}, a.title), h("span", { class: "tag" }, a.verified ? "Verified" : "Reported, not verified")),
      h("p", {}, a.description), h("p", { class: "small muted" }, `${a.category} · ${a.location} · ${fmtDate(a.published_at)}`))) : h("p", { class: "muted" }, "No local alerts published yet."),
    h("h2", {}, "Common scams"),
    h("div", { class: "grid g2" }, aw.map((a) => h("div", { class: "card" }, h("span", { class: "tag" }, a.category), h("h3", { style: "margin-top:.4rem" }, a.title), h("p", {}, a.body),
      h("b", {}, "Warning signs"), h("ul", { class: "clean" }, a.warning_signs.map((x) => h("li", {}, x))),
      h("b", {}, "Stay safe"), h("ul", { class: "clean" }, a.safety_tips.map((x) => h("li", {}, x)))))),
    h("h2", {}, "Trusted resources"),
    h("div", { class: "card scroll" }, h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, h("th", {}, "Organisation"), h("th", {}, "Use for"), h("th", {}, "Link"))),
      h("tbody", {}, res.map((r) => h("tr", {}, h("td", {}, h("b", {}, r.organization), h("div", { class: "small muted" }, r.description)), h("td", {}, r.category),
        h("td", {}, h("a", { href: r.link, target: "_blank", rel: "noopener" }, r.link.replace(/^https?:\/\//, "")))))))));
}

function pageSearch() {
  const inp = h("input", { id: "q", placeholder: "Phone number, UPI ID, website or company name", required: true, minlength: 3 });
  const out = h("div");
  const btn = h("button", { type: "submit" }, "Search");
  mount(h("h1", {}, "Search reports"), h("p", { class: "lead" }, "See whether a number, UPI ID or website has been flagged before."),
    h("div", { class: "card" }, h("form", {
      onsubmit: async (ev) => {
        ev.preventDefault();
        out.replaceChildren();
        try {
          const r = await busy(btn, () => api(`/search?q=${encodeURIComponent(inp.value.trim())}`));
          out.append(h("div", { class: "card" },
            r.matches.length ? h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, h("th", {}, "Type"), h("th", {}, "Value"), h("th", {}, "Flagged reports"))),
              h("tbody", {}, r.matches.map((m) => h("tr", {}, h("td", {}, m.type), h("td", {}, m.value), h("td", {}, m.suspicious_reports)))))
              : h("p", {}, "No flagged reports found. That does not prove it is safe."),
            r.awareness.length ? h("p", {}, "Related: ", r.awareness.map((a) => a.title).join(", ")) : null,
            h("p", { class: "small muted" }, r.note)));
        } catch (e) { out.append(errBox(e)); }
      },
    }, h("label", { for: "q" }, "Search for"), h("div", { class: "row" }, inp, btn))), out);
}

// ================================================================== STAFF
function pageLogin() {
  const email = h("input", { id: "email", type: "email", autocomplete: "username", required: true });
  const pw = h("input", { id: "pw", type: "password", autocomplete: "current-password", required: true });
  const otp = h("input", { id: "otp", inputmode: "numeric", autocomplete: "one-time-code", pattern: "[0-9 ]{6,7}", placeholder: "123456" });
  const otpWrap = h("div", { hidden: true }, h("label", { for: "otp" }, "6-digit code from your authenticator app"), otp);
  const out = h("div");
  const btn = h("button", { type: "submit" }, "Log in");
  mount(h("h1", {}, "Staff login"), h("p", { class: "lead" }, "For investigators and administrators."),
    h("div", { class: "card", style: "max-width:420px" }, h("form", {
      onsubmit: async (ev) => {
        ev.preventDefault();
        out.replaceChildren();
        const fd = new URLSearchParams({ username: email.value.trim(), password: pw.value });
        if (otp.value.trim()) fd.set("otp", otp.value.trim());
        try {
          const r = await busy(btn, async () => {
            const res = await fetch(`${API}/auth/login`, { method: "POST", body: fd });
            const data = await res.json();
            if (res.status === 401 && data.detail === "otp_required") {
              otpWrap.hidden = false; otp.focus();
              throw new Error("Enter the code from your authenticator app.");
            }
            if (!res.ok) throw new Error(data.detail || "Login failed");
            return data;
          });
          if (r.user.role === "reporter") throw new Error("This account has no staff access.");
          session = { token: r.access_token, user: r.user };
          store.set("fsap_session", JSON.stringify(session));
          location.hash = r.mfa_setup_required ? "#/staff/security" : "#/staff";
        } catch (e) { out.append(errBox(e)); }
      },
    }, h("label", { for: "email" }, "Email"), email, h("label", { for: "pw" }, "Password"), pw, otpWrap, out,
      h("div", { style: "margin-top:.8rem" }, btn))));
}

async function pageSecurity() {
  loading();
  const me = await api("/auth/me");
  const out = h("div");
  const mfaCard = h("div", { class: "card", style: "max-width:640px" });
  function renderMfa() {
    if (me.mfa_enabled) {
      mfaCard.replaceChildren(h("h3", {}, "Two-factor authentication"), okBox("On. You'll be asked for a code at every login."),
        h("p", { class: "small muted" }, "Lost your phone? Ask an administrator to reset 2FA for your account."));
      return;
    }
    const start = h("button", { onclick: async (ev) => {
      try {
        const s = await busy(ev.target, () => api("/auth/mfa/setup", { method: "POST" }));
        const code = h("input", { inputmode: "numeric", placeholder: "123456", "aria-label": "Code", style: "max-width:160px" });
        mfaCard.replaceChildren(h("h3", {}, "Set up two-factor authentication"),
          h("ol", { class: "clean" },
            h("li", {}, "Install Google Authenticator, Microsoft Authenticator or Authy on your phone."),
            h("li", {}, "Add an account → \"Enter a setup key\". Account: ", h("b", {}, me.email), ", key:"),
            h("li", {}, "Type the 6-digit code the app shows:")),
          h("pre", { class: "text", style: "font-size:1.1rem;letter-spacing:.08em" }, s.secret.match(/.{1,4}/g).join(" ")),
          h("div", { class: "row" }, code, h("button", { onclick: async (e2) => {
            try { await busy(e2.target, () => api("/auth/mfa/enable", { method: "POST", json: { code: code.value } })); me.mfa_enabled = true; renderMfa(); }
            catch (e) { out.replaceChildren(errBox(e)); } } }, "Turn on")), out,
          h("p", { class: "small muted" }, "Setup link for apps that accept one: ", h("code", { style: "word-break:break-all" }, s.otpauth_uri)));
      } catch (e) { out.replaceChildren(errBox(e)); }
    } }, "Set up 2FA");
    mfaCard.replaceChildren(h("h3", {}, "Two-factor authentication"),
      h("div", { class: "note" }, "Off. Staff accounts can see personal data in reports and evidence — please turn this on."),
      h("div", { style: "margin-top:.7rem" }, start), out);
  }
  renderMfa();
  const cur = h("input", { type: "password", autocomplete: "current-password", "aria-label": "Current password" });
  const nw = h("input", { type: "password", autocomplete: "new-password", "aria-label": "New password" });
  const pwOut = h("div");
  mount(h("h1", {}, "My security"), h("p", { class: "lead" }, `${me.name} · ${me.email} · ${me.role}`), mfaCard,
    h("div", { class: "card", style: "max-width:640px" }, h("h3", {}, "Change password"),
      h("label", {}, "Current password"), cur, h("label", {}, "New password (10+ characters, letters and numbers)"), nw,
      h("div", { style: "margin-top:.7rem" }, h("button", { onclick: async (ev) => {
        try {
          const r = await busy(ev.target, () => api("/auth/change-password", { method: "POST", json: { current_password: cur.value, new_password: nw.value } }));
          session.token = r.access_token; store.set("fsap_session", JSON.stringify(session));
          cur.value = nw.value = ""; pwOut.replaceChildren(okBox("Password changed. Other sessions were signed out."));
        } catch (e) { pwOut.replaceChildren(errBox(e)); } } }, "Change password")), pwOut));
}

async function pageUsers() {
  if (!isAdmin()) return mount(errBox(new Error("Admins only.")));
  loading();
  const users = await api("/auth/users");
  const out = h("div");
  const roles = ["investigator", "ml_admin", "admin", "superadmin", "reporter"];
  const patch = async (id, body) => { try { await api(`/auth/users/${id}`, { method: "PATCH", json: body }); route(); } catch (e) { out.replaceChildren(errBox(e)); } };
  const form = h("form", { onsubmit: async (ev) => {
    ev.preventDefault();
    const body = Object.fromEntries(new FormData(form).entries());
    try { await api("/auth/users", { method: "POST", json: body }); route(); } catch (e) { out.replaceChildren(errBox(e)); }
  } },
    h("div", { class: "grid g2" }, h("div", {}, h("label", {}, "Name"), h("input", { name: "name", required: true })),
      h("div", {}, h("label", {}, "Email"), h("input", { name: "email", type: "email", required: true }))),
    h("div", { class: "grid g2" }, h("div", {}, h("label", {}, "Temporary password"), h("input", { name: "password", type: "text", required: true, minlength: 10 })),
      h("div", {}, h("label", {}, "Role"), h("select", { name: "role" }, roles.map((r) => h("option", { value: r }, r))))),
    h("div", { style: "margin-top:.7rem" }, h("button", { type: "submit" }, "Create user")));
  mount(h("h1", {}, "Users"), h("p", { class: "lead" }, "Staff accounts and roles. Every change is recorded in the audit log."), out,
    h("div", { class: "card scroll" }, h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["User", "Role", "2FA", "Status", "Last login", ""].map((x) => h("th", {}, x)))),
      h("tbody", {}, users.map((u) => {
        const roleSel = h("select", { "aria-label": `Role for ${u.email}`, disabled: u.id === session.user.id, onchange: () => patch(u.id, { role: roleSel.value }) },
          roles.map((r) => h("option", { value: r, selected: r === u.role }, r)));
        return h("tr", {}, h("td", {}, h("b", {}, u.name), h("div", { class: "small muted" }, u.email)), h("td", {}, roleSel),
          h("td", {}, u.mfa_enabled ? h("span", { class: "badge Low" }, "On") : h("span", { class: "badge Medium" }, "Off")),
          h("td", {}, !u.active ? h("span", { class: "badge Critical" }, "Disabled") : u.locked ? h("span", { class: "badge High" }, "Locked") : "Active"),
          h("td", { class: "small" }, fmtDate(u.last_login_at)),
          h("td", {}, u.id === session.user.id ? h("span", { class: "small muted" }, "you") : h("div", { class: "row" },
            u.locked ? h("button", { class: "small ghost", onclick: () => patch(u.id, { unlock: true }) }, "Unlock") : null,
            u.mfa_enabled ? h("button", { class: "small ghost", onclick: () => patch(u.id, { reset_mfa: true }) }, "Reset 2FA") : null,
            h("button", { class: "small ghost", onclick: () => patch(u.id, { active: !u.active }) }, u.active ? "Disable" : "Enable"))));
      })))),
    h("div", { class: "card", style: "max-width:720px" }, h("h3", {}, "Add a staff member"), form));
}

function barList(obj, order) {
  const entries = order ? order.filter((k) => obj[k] != null).map((k) => [k, obj[k]]) : Object.entries(obj).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map((e) => e[1]));
  if (!entries.length) return h("p", { class: "muted small" }, "No data yet.");
  return h("div", { class: "bars" }, entries.map(([k, v]) => h("div", { class: "bar" }, h("span", {}, k), h("span", { class: "track" }, h("i", { style: `width:${(v / max) * 100}%;${LEVEL_COLOR[k] ? `background:${LEVEL_COLOR[k]}` : ""}` })), h("b", {}, v))));
}

async function pageDashboard() {
  loading();
  const s = await api("/stats");
  const stat = (n, l, href) => h("a", { class: "card stat", href, style: "text-decoration:none;color:inherit;margin:0" }, h("div", { class: "n" }, n), h("div", { class: "l" }, l));
  mount(h("h1", {}, "Dashboard"), h("p", { class: "lead" }, `Signed in as ${session.user.name} (${session.user.role}).`),
    h("div", { class: "grid g4" }, stat(s.review_queue, "Waiting for review", "#/staff/queue"), stat(s.new_alerts, "New alerts", "#/staff/alerts"),
      stat(s.open_cases, "Open cases", "#/staff/cases"), stat(s.items_total, "Items analysed", "#/staff/queue"), stat(s.reports_total, "User reports", "#/staff/reports")),
    h("div", { class: "grid g2", style: "margin-top:1rem" },
      h("div", { class: "card" }, h("h3", {}, "Risk distribution"), barList(s.risk_distribution, LEVELS)),
      h("div", { class: "card" }, h("h3", {}, "Scam categories"), barList(s.categories)),
      h("div", { class: "card" }, h("h3", {}, "Top indicators"), barList(Object.fromEntries(s.top_indicators.map((x) => [x.rule, x.hits])))),
      h("div", { class: "card" }, h("h3", {}, "Repeated identifiers"),
        s.repeated_entities.length ? h("table", { class: "tbl" }, h("tbody", {}, s.repeated_entities.map((e) => h("tr", {}, h("td", {}, h("span", { class: "tag" }, e.type)), h("td", {}, e.value), h("td", {}, `${e.items} items`)))))
          : h("p", { class: "muted small" }, "No phone, UPI or domain seen twice yet.")),
      h("div", { class: "card" }, h("h3", {}, "By source"), barList(Object.fromEntries(s.by_source.map((x) => [x.name, x.items]))))));
}

function itemsTable(items, { select } = {}) {
  if (!items.length) return h("p", { class: "muted" }, "Nothing here.");
  return h("div", { class: "scroll" }, h("table", { class: "tbl" },
    h("thead", {}, h("tr", {}, select ? h("th", {}, "") : null, h("th", {}, "Risk"), h("th", {}, "Text"), h("th", {}, "From"), h("th", {}, "Category"), h("th", {}, "Status"), h("th", {}, "When"))),
    h("tbody", {}, items.map((i) => h("tr", { class: "click", onclick: (ev) => { if (ev.target.type !== "checkbox") location.hash = `#/staff/item/${i.id}`; } },
      select ? h("td", {}, h("input", { type: "checkbox", value: i.id, "aria-label": `Select item ${i.id}`, style: "width:auto" })) : null,
      h("td", {}, badge(i.risk_level), h("div", { class: "small muted" }, Math.round(i.risk_score))),
      h("td", {}, h("div", { class: "clip" }, i.text || i.ocr_text || "(image only)")),
      h("td", {}, i.platform || i.origin, i.author_handle ? h("div", { class: "small muted" }, i.author_handle) : null),
      h("td", {}, i.category || "—"), h("td", {}, i.label ? h("span", { class: "tag" }, i.label) : i.review_status),
      h("td", { class: "small" }, fmtDate(i.posted_at || i.collected_at)))))));
}

async function pageQueue() {
  const params = new URLSearchParams(location.hash.split("?")[1] || "");
  const level = h("select", { "aria-label": "Risk level" }, ["", "Critical", "High", "Medium", "Low"].map((l) => h("option", { value: l }, l || "All levels")));
  const status = h("select", { "aria-label": "Review status" }, [["pending", "Waiting for review"], ["", "All"], ["reviewed", "Reviewed"]].map(([v, l]) => h("option", { value: v }, l)));
  const origin = h("select", { "aria-label": "Origin" }, [["", "Reports + monitoring"], ["report", "User reports"], ["monitor", "Monitoring"]].map(([v, l]) => h("option", { value: v }, l)));
  const q = h("input", { placeholder: "Search text", "aria-label": "Search text" });
  const list = h("div");
  const selBtn = h("button", { class: "ghost small", onclick: () => newCaseFromSelection() }, "Create case from selected");
  async function load() {
    const p = new URLSearchParams();
    if (level.value) p.set("level", level.value);
    if (status.value) p.set("review_status", status.value);
    if (origin.value) p.set("origin", origin.value);
    if (q.value) p.set("q", q.value);
    list.replaceChildren(h("p", { class: "muted" }, "Loading…"));
    try { list.replaceChildren(itemsTable(await api(`/items?${p}`), { select: true })); } catch (e) { list.replaceChildren(errBox(e)); }
  }
  async function newCaseFromSelection() {
    const ids = [...list.querySelectorAll("input[type=checkbox]:checked")].map((c) => +c.value);
    if (!ids.length) return alertInline("Select at least one item.");
    const title = window.prompt("Case title", "Suspected scam campaign");
    if (!title) return;
    try { const c = await api("/cases", { method: "POST", json: { title, item_ids: ids } }); location.hash = `#/staff/case/${c.id}`; } catch (e) { alertInline(e.message); }
  }
  function alertInline(msg) { list.prepend(errBox(new Error(msg))); }
  if (params.get("level")) level.value = params.get("level");
  [level, status, origin].forEach((s) => s.addEventListener("change", load));
  q.addEventListener("keydown", (e) => { if (e.key === "Enter") load(); });
  mount(h("h1", {}, "Review queue"), h("p", { class: "lead" }, "Highest risk first. Open an item to label it or add it to a case."),
    h("div", { class: "card" }, h("div", { class: "toolbar" }, status, level, origin, q, h("button", { class: "small", onclick: load }, "Filter"), selBtn), list));
  load();
}

async function pageItem(id) {
  loading();
  const i = await api(`/items/${id}`);
  const out = h("div");
  const labelBtn = (label, text) => h("button", { class: i.label === label ? "small" : "small ghost", onclick: async (ev) => {
    try { await busy(ev.target, () => api(`/items/${id}/label`, { method: "POST", json: { label } })); route(); } catch (e) { out.replaceChildren(errBox(e)); } } }, text);
  const caseSel = h("select", { "aria-label": "Add to case" });
  const cases = await api("/cases");
  caseSel.replaceChildren(h("option", { value: "" }, "Add to existing case…"), ...cases.filter((c) => !c.status.startsWith("Closed")).map((c) => h("option", { value: c.id }, `${c.code} — ${c.title}`)));
  mount(
    h("p", {}, h("a", { href: "#/staff/queue" }, "← Review queue")),
    h("div", { class: "row spread" }, h("h1", {}, `Item #${i.id}`), h("div", { class: "row" }, badge(i.risk_level), h("b", {}, Math.round(i.risk_score)), i.category ? h("span", { class: "tag" }, i.category) : null)),
    i.duplicate_of_id ? h("div", { class: "note" }, "Exact duplicate of ", h("a", { href: `#/staff/item/${i.duplicate_of_id}` }, `item #${i.duplicate_of_id}`)) : null,
    i.suggested_case_id ? h("div", { class: "note" }, "Shares identifiers with ", h("a", { href: `#/staff/case/${i.suggested_case_id}` }, `case #${i.suggested_case_id}`)) : null,
    h("div", { class: "grid g2" },
      h("div", { class: "card" }, h("h3", {}, "Content"), h("pre", { class: "text" }, i.text || "(no text)"),
        i.ocr_text ? [h("h3", { style: "margin-top:.8rem" }, "Text read from images"), h("pre", { class: "text" }, i.ocr_text)] : null,
        h("p", { class: "small muted" }, `${i.origin} · ${i.platform || "—"} · ${i.author_handle || ""} · posted ${fmtDate(i.posted_at)} · collected ${fmtDate(i.collected_at)}`),
        i.url ? h("p", { class: "small" }, h("a", { href: i.url, target: "_blank", rel: "noopener noreferrer" }, i.url)) : null),
      h("div", {},
        h("div", { class: "card" }, h("h3", {}, "Why it was flagged"), i.explanation.length ? h("ul", { class: "clean" }, i.explanation.map((x) => h("li", {}, x))) : h("p", { class: "muted" }, "No indicators.")),
        h("div", { class: "card" }, h("h3", {}, "Decision"), h("div", { class: "row" }, labelBtn("scam", "Scam"), labelBtn("not_scam", "Not scam"), labelBtn("unsure", "Unsure")),
          h("p", { class: "small muted" }, "Labels train the ML model later."),
          h("div", { class: "row", style: "margin-top:.6rem" }, caseSel, h("button", { class: "small", onclick: async (ev) => {
            try {
              if (caseSel.value) { await busy(ev.target, () => api(`/cases/${caseSel.value}/items`, { method: "POST", json: { item_ids: [i.id] } })); location.hash = `#/staff/case/${caseSel.value}`; }
              else { const title = window.prompt("New case title", `${i.category || "Suspected"} scam`); if (!title) return; const c = await api("/cases", { method: "POST", json: { title, item_ids: [i.id] } }); location.hash = `#/staff/case/${c.id}`; }
            } catch (e) { out.replaceChildren(errBox(e)); } } }, "Add to case")), out))),
    h("div", { class: "grid g2" },
      h("div", { class: "card" }, h("h3", {}, "Identifiers"), i.entities.length ? h("table", { class: "tbl" }, h("tbody", {}, i.entities.map((e) => h("tr", {}, h("td", {}, h("span", { class: "tag" }, e.type)), h("td", {}, e.value), h("td", { class: "small muted" }, `seen ${e.occurrences}×`))))) : h("p", { class: "muted" }, "None found.")),
      h("div", { class: "card" }, h("h3", {}, "Signals"), h("table", { class: "tbl" }, h("tbody", {}, i.detections.map((d) => h("tr", {}, h("td", {}, d.signal), h("td", {}, d.details.name || d.details.label || d.model_version || ""), h("td", {}, (d.details.evidence || []).join(", ")), h("td", {}, d.score.toFixed(2)))))),
        i.similar.length ? [h("h3", { style: "margin-top:.8rem" }, "Similar items"), h("p", {}, i.similar.map((s) => h("a", { href: `#/staff/item/${s.item_id}`, style: "margin-right:.6rem" }, `#${s.item_id} (${Math.round(s.score * 100)}%)`)))] : null,
        i.engagement.length ? [h("h3", { style: "margin-top:.8rem" }, "Engagement"), h("p", { class: "small" }, i.engagement.map((e) => `${fmtDate(e.captured_at)}: ${["views", "likes", "comments", "replies", "forwards"].filter((k) => e[k] != null).map((k) => `${e[k]} ${k}`).join(", ")}`).join(" | "))] : null)));
}

async function pageCases() {
  loading();
  const cases = await api("/cases");
  mount(h("h1", {}, "Cases"), h("p", { class: "lead" }, "Create cases from the review queue or an item page."),
    h("div", { class: "card scroll" }, cases.length ? h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["Code", "Title", "Status", "Priority", "Category", "Opened"].map((x) => h("th", {}, x)))),
      h("tbody", {}, cases.map((c) => h("tr", { class: "click", onclick: () => (location.hash = `#/staff/case/${c.id}`) }, h("td", {}, h("b", {}, c.code)), h("td", {}, c.title), h("td", {}, c.status), h("td", {}, c.priority), h("td", {}, c.category || "—"), h("td", { class: "small" }, fmtDate(c.created_at))))))
      : h("p", { class: "muted" }, "No cases yet.")));
}

async function pageCase(id) {
  loading();
  const c = await api(`/cases/${id}`);
  const out = h("div");
  const status = h("select", { "aria-label": "Status" }, ["Open", "Investigating", "Escalated", "Closed - Confirmed", "Closed - Not Scam"].map((s) => h("option", { value: s, selected: s === c.status }, s)));
  const priority = h("select", { "aria-label": "Priority" }, ["Low", "Medium", "High", "Critical"].map((s) => h("option", { value: s, selected: s === c.priority }, s)));
  const note = h("textarea", { placeholder: "Investigation note", style: "min-height:70px" });
  const evFile = h("input", { type: "file", "aria-label": "Evidence file" });
  const evNote = h("input", { placeholder: "Evidence note or URL", "aria-label": "Evidence note" });

  const save = h("button", { onclick: async (ev) => {
    try { await busy(ev.target, () => api(`/cases/${id}`, { method: "PATCH", json: { status: status.value, priority: priority.value, note: note.value || null } })); route(); } catch (e) { out.replaceChildren(errBox(e)); } } }, "Save");
  const watch = h("button", { class: "ghost", onclick: async (ev) => {
    try { const r = await busy(ev.target, () => api(`/cases/${id}/watch-entities?days=30`, { method: "POST" })); out.replaceChildren(okBox(`${r.added} identifier(s) added to the watchlist for 30 days.`)); setTimeout(route, 900); } catch (e) { out.replaceChildren(errBox(e)); } } }, "Watch identifiers for 30 days");
  const addEv = h("button", { class: "small", onclick: async (ev) => {
    const fd = new FormData();
    if (evFile.files[0]) fd.append("file", evFile.files[0]);
    fd.append("note", evNote.value);
    try { await busy(ev.target, () => api(`/cases/${id}/evidence`, { method: "POST", form: fd })); route(); } catch (e) { out.replaceChildren(errBox(e)); } } }, "Add evidence");

  async function verify(evId, cell) {
    try { const r = await api(`/evidence/${evId}/verify`); cell.replaceChildren(h("span", { class: `badge ${r.intact ? "Low" : "Critical"}` }, r.intact ? "Intact" : "Tampered")); } catch (e) { cell.replaceChildren(e.message); }
  }
  async function download(ev) {
    try {
      const res = await api(`/evidence/${ev.id}/download`, { raw: true });
      const url = URL.createObjectURL(await res.blob());
      const a = h("a", { href: url, download: ev.filename || `evidence-${ev.id}` });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) { out.replaceChildren(errBox(e)); }
  }

  mount(
    h("p", {}, h("a", { href: "#/staff/cases" }, "← Cases")),
    h("div", { class: "row spread" }, h("div", {}, h("h1", {}, c.title), h("p", { class: "muted", style: "margin:0" }, `${c.code} · opened ${fmtDate(c.created_at)}${c.closed_at ? ` · closed ${fmtDate(c.closed_at)}` : ""}`)), h("span", { class: "tag" }, c.status)),
    h("div", { class: "grid g2", style: "margin-top:1rem" },
      h("div", { class: "card" }, h("h3", {}, "Update"), h("div", { class: "grid g2" }, h("div", {}, h("label", {}, "Status"), status), h("div", {}, h("label", {}, "Priority"), priority)),
        h("label", {}, "Note"), note, h("div", { class: "row", style: "margin-top:.7rem" }, save, watch), out,
        c.notes.length ? [h("h3", { style: "margin-top:1rem" }, "Notes"), h("ul", { class: "clean" }, c.notes.map((n) => h("li", {}, h("span", { class: "small muted" }, fmtDate(n.at), " — "), n.text)))] : null),
      h("div", { class: "card" }, h("h3", {}, "Identifiers in this case"),
        c.entities.length ? h("table", { class: "tbl" }, h("tbody", {}, c.entities.map((e) => h("tr", {}, h("td", {}, h("span", { class: "tag" }, e.type)), h("td", {}, e.value))))) : h("p", { class: "muted" }, "None."),
        h("h3", { style: "margin-top:1rem" }, "Watchlist"),
        c.watchlist.length ? h("ul", { class: "clean" }, c.watchlist.map((w) => h("li", {}, `${w.type}: ${w.value} `, h("span", { class: "small muted" }, w.active ? `until ${fmtDate(w.ends_at)}` : "(ended)")))) : h("p", { class: "muted small" }, "Not watching anything yet."))),
    h("div", { class: "card" }, h("h3", {}, `Items (${c.items.length})`), itemsTable(c.items)),
    h("div", { class: "card" }, h("h3", {}, "Timeline"), c.timeline.length ? h("ul", { class: "clean" }, c.timeline.map((t) => h("li", {}, h("span", { class: "small muted" }, fmtDate(t.at)), " — ", h("a", { href: `#/staff/item/${t.item_id}` }, `item #${t.item_id}`), ` on ${t.platform || "report"} `, badge(t.risk_level)))) : h("p", { class: "muted" }, "Empty.")),
    h("div", { class: "card scroll" }, h("h3", {}, `Evidence (${c.evidence.length})`),
      h("p", { class: "small muted" }, "Every file and text snapshot has a SHA-256 hash recorded at capture. Verify recomputes it."),
      h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["#", "Type", "Content", "SHA-256", "Captured", "Integrity", ""].map((x) => h("th", {}, x)))),
        h("tbody", {}, c.evidence.map((e) => {
          const cell = h("td", {}, h("button", { class: "small ghost", onclick: () => verify(e.id, cell) }, "Verify"));
          return h("tr", {}, h("td", {}, e.id), h("td", {}, e.type), h("td", {}, h("div", { class: "clip" }, e.filename || e.content || "")),
            h("td", { class: "small" }, h("code", {}, `${e.sha256.slice(0, 16)}…`)), h("td", { class: "small" }, fmtDate(e.captured_at)), cell,
            h("td", {}, e.type === "text" ? null : h("button", { class: "small ghost", onclick: () => download(e) }, "Download")));
        }))),
      h("div", { class: "row", style: "margin-top:.8rem" }, evFile, evNote, addEv)));
}

async function pageAlerts() {
  loading();
  const st = h("select", { "aria-label": "Alert status" }, [["New", "New"], ["Acknowledged", "Acknowledged"], ["", "All"]].map(([v, l]) => h("option", { value: v }, l)));
  const list = h("div");
  async function load() {
    const alerts = await api(`/alerts${st.value ? `?status=${st.value}` : ""}`);
    list.replaceChildren(alerts.length ? h("div", { class: "scroll" }, h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["Severity", "Message", "Sent via", "When", ""].map((x) => h("th", {}, x)))),
      h("tbody", {}, alerts.map((a) => h("tr", {}, h("td", {}, badge(a.severity)), h("td", {}, h("div", { class: "clip" }, a.message), a.item_id ? h("a", { class: "small", href: `#/staff/item/${a.item_id}` }, `item #${a.item_id}`) : null, a.case_id ? h("a", { class: "small", href: `#/staff/case/${a.case_id}`, style: "margin-left:.5rem" }, `case #${a.case_id}`) : null),
        h("td", { class: "small" }, a.sent_channels.join(", ")), h("td", { class: "small" }, fmtDate(a.created_at)),
        h("td", {}, h("div", { class: "row" }, a.status === "New" ? h("button", { class: "small ghost", onclick: () => setStatus(a.id, "Acknowledged") }, "Acknowledge") : null,
          a.status !== "Resolved" ? h("button", { class: "small ghost", onclick: () => setStatus(a.id, "Resolved") }, "Resolve") : h("span", { class: "tag" }, "Resolved"))))))))
      : h("p", { class: "muted" }, "No alerts."));
  }
  async function setStatus(id, status) { await api(`/alerts/${id}`, { method: "PATCH", json: { status } }); load(); }
  st.addEventListener("change", load);
  mount(h("h1", {}, "Alerts"), h("p", { class: "lead" }, "Raised when an item reaches High risk, a watched identifier reappears, or a source fails."), h("div", { class: "card" }, h("div", { class: "toolbar" }, st), list));
  await load();
}

async function pageReports() {
  loading();
  const reports = await api("/reports");
  const statuses = ["Submitted", "Under Review", "Linked to Case", "Verified", "Unverified", "Resolved"];
  const localOut = h("div");
  const t = h("input", { placeholder: "Title" }), d = h("textarea", { placeholder: "What should people in Belagavi watch out for?", style: "min-height:80px" });
  const cat = h("select", {}, ["investment", "job", "loan", "phishing", "giveaway", "impersonation", "other"].map((x) => h("option", { value: x }, x)));
  const ver = h("input", { type: "checkbox", style: "width:auto" });
  mount(h("h1", {}, "User reports"), h("p", { class: "lead" }, "Moderate citizen reports. Linking an item to a case updates its report automatically."),
    h("div", { class: "card scroll" }, reports.length ? h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["Reference", "Risk", "Platform", "Details", "Submitted", "Status"].map((x) => h("th", {}, x)))),
      h("tbody", {}, reports.map((r) => {
        const sel = h("select", { "aria-label": `Status for ${r.reference_code}`, onchange: async () => { try { await api(`/reports/${r.id}`, { method: "PATCH", json: { status: sel.value } }); } catch (e) { alert(e.message); } } }, statuses.map((s) => h("option", { value: s, selected: s === r.status }, s)));
        return h("tr", {}, h("td", {}, h("b", {}, r.reference_code)), h("td", {}, r.risk_level ? badge(r.risk_level) : "—"), h("td", {}, r.platform || "—"),
          h("td", {}, h("div", { class: "clip" }, [r.company_name, r.account_handle, r.description].filter(Boolean).join(" · ") || "—"), r.item_id ? h("a", { class: "small", href: `#/staff/item/${r.item_id}` }, "Open item") : null),
          h("td", { class: "small" }, fmtDate(r.submitted_at)), h("td", {}, sel));
      }))) : h("p", { class: "muted" }, "No reports yet.")),
    isAdmin() ? h("div", { class: "card", style: "max-width:640px" }, h("h3", {}, "Publish a Belagavi alert"), t, h("div", { class: "row", style: "margin:.5rem 0" }, cat, h("label", { class: "check", style: "margin:0" }, ver, "Verified by an authority")), d,
      h("div", { style: "margin-top:.6rem" }, h("button", { onclick: async (ev) => {
        try { await busy(ev.target, () => api("/local-alerts", { method: "POST", json: { title: t.value, description: d.value, category: cat.value, verified: ver.checked } })); localOut.replaceChildren(okBox("Published. It appears under Learn & alerts.")); t.value = d.value = ""; }
        catch (e) { localOut.replaceChildren(errBox(e)); } } }, "Publish")), localOut) : null);
}

async function pageSources() {
  loading();
  const [sources, types] = await Promise.all([api("/sources"), isAdmin() ? api("/sources/types") : Promise.resolve([])]);
  const out = h("div");
  const row = (s) => h("tr", {}, h("td", {}, h("b", {}, s.name), h("div", { class: "small muted" }, `${s.type} · ${s.identifier}`)),
    h("td", {}, h("span", { class: `badge ${s.status === "active" ? "Low" : s.status === "failed" ? "Critical" : "Medium"}` }, s.status)),
    h("td", {}, s.items_collected), h("td", { class: "small" }, fmtDate(s.last_fetch_at), s.last_error ? h("div", { class: "small", style: "color:var(--crit)" }, s.last_error) : null),
    h("td", {}, isAdmin() ? h("div", { class: "row" },
      h("button", { class: "small", onclick: async (ev) => { try { const r = await busy(ev.target, () => api(`/sources/${s.id}/collect`, { method: "POST" })); out.replaceChildren(r.error ? errBox(new Error(r.error)) : okBox(`${r.new} new item(s) collected.`)); setTimeout(route, 1200); } catch (e) { out.replaceChildren(errBox(e)); } } }, "Collect now"),
      h("button", { class: "small ghost", onclick: async (ev) => { try { const r = await busy(ev.target, () => api(`/sources/${s.id}/validate`, { method: "POST" })); out.replaceChildren(r.ok ? okBox(r.message) : errBox(new Error(r.message))); } catch (e) { out.replaceChildren(errBox(e)); } } }, "Test"),
      h("button", { class: "small ghost", onclick: async () => { await api(`/sources/${s.id}`, { method: "PATCH", json: { status: s.status === "paused" ? "active" : "paused" } }); route(); } }, s.status === "paused" ? "Resume" : "Pause")) : null));

  const form = h("form", { onsubmit: async (ev) => {
    ev.preventDefault();
    const fd = new FormData(form);
    const body = Object.fromEntries(fd.entries());
    body.poll_interval_sec = +body.poll_interval_sec;
    try { const r = await api("/sources", { method: "POST", json: body }); out.replaceChildren(r.validation.ok ? okBox(`Added. ${r.validation.message}`) : errBox(new Error(`Added, but not working yet: ${r.validation.message}`))); setTimeout(route, 1500); }
    catch (e) { out.replaceChildren(errBox(e)); }
  } },
    h("div", { class: "grid g2" }, h("div", {}, h("label", {}, "Name"), h("input", { name: "name", required: true, placeholder: "Team test channel" })),
      h("div", {}, h("label", {}, "Type"), h("select", { name: "type" }, types.map((t) => h("option", { value: t.type }, `${t.type} (Tier ${t.tier})`))))),
    h("div", { class: "grid g2" }, h("div", {}, h("label", {}, "Identifier"), h("input", { name: "identifier", required: true, placeholder: "-1001234567890, channel username, URL or hashtag" })),
      h("div", {}, h("label", {}, "Poll every (seconds)"), h("input", { name: "poll_interval_sec", type: "number", min: 60, value: 300 }))),
    h("label", {}, "How are we authorized to collect this?"), h("input", { name: "authorization_note", required: true, minlength: 3, placeholder: "Team-owned channel, bot added as admin on …" }),
    h("div", { style: "margin-top:.7rem" }, h("button", { type: "submit" }, "Add source")));

  mount(h("h1", {}, "Monitoring sources"), h("p", { class: "lead" }, "Only authorized sources. Instagram and Facebook stay disabled until Meta approves the app."),
    out, h("div", { class: "card scroll" }, sources.length ? h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["Source", "Status", "Items", "Last collected", ""].map((x) => h("th", {}, x)))), h("tbody", {}, sources.map(row))) : h("p", { class: "muted" }, "No sources yet.")),
    isAdmin() ? h("div", { class: "card" }, h("h3", {}, "Add a source"), form,
      h("p", { class: "small muted" }, "Telegram bot: run ", h("code", {}, "python -m app.tools.telegram_setup bot"), " to find the chat ID.")) : null);
}

async function pageRules() {
  loading();
  const [rules, settings] = await Promise.all([api("/rules"), api("/settings")]);
  const out = h("div");
  const sample = h("textarea", { placeholder: "Paste a message to see which rules match", style: "min-height:80px" });
  const testOut = h("div");
  const byCat = {};
  rules.forEach((r) => (byCat[r.category] = byCat[r.category] || []).push(r));
  const canEdit = isAdmin() || session.user.role === "ml_admin";

  const nf = h("form", { onsubmit: async (ev) => {
    ev.preventDefault();
    const f = Object.fromEntries(new FormData(nf).entries());
    const terms = f.terms.split(",").map((x) => x.trim()).filter(Boolean);
    const body = { name: f.name, type: f.type, category: f.category, weight: +f.weight, explanation: f.explanation,
      pattern: f.type === "keyword" ? { terms } : f.type === "phrase_list" ? { all: terms } : { regex: f.terms } };
    try { await api("/rules", { method: "POST", json: body }); route(); } catch (e) { out.replaceChildren(errBox(e)); }
  } },
    h("div", { class: "grid g2" }, h("div", {}, h("label", {}, "Name"), h("input", { name: "name", required: true })),
      h("div", {}, h("label", {}, "Type"), h("select", { name: "type" }, [["keyword", "Any of these words"], ["phrase_list", "All of these phrases"], ["regex", "Regular expression"]].map(([v, l]) => h("option", { value: v }, l))))),
    h("label", {}, "Words / phrases (comma separated) or regex"), h("input", { name: "terms", required: true, placeholder: "usdt doubling, crypto doubling" }),
    h("div", { class: "grid g2" }, h("div", {}, h("label", {}, "Category"), h("input", { name: "category", required: true, value: "investment" })),
      h("div", {}, h("label", {}, "Weight (0–1)"), h("input", { name: "weight", type: "number", min: 0, max: 1, step: 0.05, value: 0.3 }))),
    h("label", {}, "Shown to users as"), h("input", { name: "explanation", placeholder: "Promises to double crypto" }),
    h("div", { style: "margin-top:.7rem" }, h("button", { type: "submit" }, "Add rule")));

  const toggle = (r) => h("input", { type: "checkbox", style: "width:auto", checked: r.active, disabled: !canEdit, "aria-label": `Active: ${r.name}`, onchange: async (ev) => {
    try { await api(`/rules/${r.id}`, { method: "PUT", json: { name: r.name, type: r.type, pattern: r.pattern, category: r.category, weight: r.weight, scope: r.scope, explanation: r.explanation, active: ev.target.checked } }); }
    catch (e) { ev.target.checked = !ev.target.checked; out.replaceChildren(errBox(e)); } } });

  const patternText = (r) => r.pattern.terms ? r.pattern.terms.join(", ") : r.pattern.all ? `ALL: ${r.pattern.all.join(" + ")}` : r.pattern.regex ? `/${r.pattern.regex}/` :
    r.pattern.metric ? `${r.pattern.metric} ${r.pattern.op} ${r.pattern.value}` : `${r.pattern.entity_type}${r.pattern.values ? `: ${r.pattern.values.join(", ")}` : ""}`;

  mount(h("h1", {}, "Detection rules"), h("p", { class: "lead" }, `${rules.length} rules. Risk bands: Medium ≥ ${settings.risk_bands.medium}, High ≥ ${settings.risk_bands.high}, Critical ≥ ${settings.risk_bands.critical}. Review queue from ${settings.thresholds.review}.`),
    out,
    h("div", { class: "card" }, h("h3", {}, "Test a message"), sample, h("div", { style: "margin-top:.6rem" }, h("button", { class: "small", onclick: async (ev) => {
      try { const r = await busy(ev.target, () => api("/analyze", { method: "POST", json: { text: sample.value } })); testOut.replaceChildren(resultCard(r)); } catch (e) { testOut.replaceChildren(errBox(e)); } } }, "Run")), testOut),
    Object.entries(byCat).map(([cat, list]) => h("div", { class: "card scroll" }, h("h3", {}, cat),
      h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["On", "Rule", "Matches", "Weight", "v"].map((x) => h("th", {}, x)))),
        h("tbody", {}, list.map((r) => h("tr", {}, h("td", {}, toggle(r)), h("td", {}, h("b", {}, r.name), h("div", { class: "small muted" }, r.explanation)), h("td", { class: "small" }, h("div", { class: "clip" }, patternText(r))), h("td", {}, r.weight), h("td", {}, r.version))))))),
    canEdit ? h("div", { class: "card" }, h("h3", {}, "Add a rule"), nf) : null);
}

async function pageAudit() {
  if (!isAdmin()) return mount(errBox(new Error("Admins only.")));
  loading();
  const rows = await api("/audit?limit=300");
  mount(h("h1", {}, "Audit log"), h("p", { class: "lead" }, "Append-only record of administrative and investigative actions."),
    h("div", { class: "card scroll" }, h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["When", "User", "Action", "Object", "Change"].map((x) => h("th", {}, x)))),
      h("tbody", {}, rows.map((a) => h("tr", {}, h("td", { class: "small" }, fmtDate(a.at)), h("td", {}, a.user_id ?? "—"), h("td", {}, a.action), h("td", {}, `${a.object_type} ${a.object_id}`),
        h("td", { class: "small" }, h("div", { class: "clip" }, a.after ? JSON.stringify(a.after) : ""))))))));
}

route();
