/* Interactive Freshworks Company Intelligence Dashboard */

let INTEL = null;
const state = {
  search: "",
  productCategory: "ALL",
  leaderTier: "ALL",
  department: "ALL",
  networkType: "ALL",
  region: "ALL",
  selectedOfficeId: "san-mateo",
};

const charts = {};

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function initials(name) {
  return String(name || "")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("");
}

function matchesSearch(haystack) {
  if (!state.search) return true;
  return String(haystack || "").toLowerCase().includes(state.search);
}

// Project lat/lon onto our stylized 960x420 SVG world map
function projectCoords(lat, lon) {
  const x = ((lon + 180) / 360) * 960;
  const y = ((90 - lat) / 180) * 420;
  return { x: Math.max(24, Math.min(936, x)), y: Math.max(24, Math.min(396, y)) };
}

async function init() {
  const res = await fetch("./data/company_intelligence.json", { cache: "no-store" });
  if (!res.ok) throw new Error(`Failed to load dataset (${res.status})`);
  INTEL = await res.json();

  renderLiveStatus();
  setupControls();
  renderOverview();
  renderProducts();
  renderLeadership();
  renderNetwork();
  renderAnalytics();
  renderLocations();
  renderAudit();

  if (window.lucide) lucide.createIcons();
  window.addEventListener("resize", () => {
    Object.values(charts).forEach((ch) => ch && ch.resize());
  });
}

function formatUtcDate(isoStr) {
  if (!isoStr) return "Unknown";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return isoStr;
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }) + " UTC";
}

function renderLiveStatus() {
  const badge = document.getElementById("liveSyncBadge");
  const textEl = document.getElementById("liveSyncText");
  if (!badge || !textEl) return;

  const scraped = INTEL?.audit?.last_scraped_utc;
  const updated = INTEL?.audit?.pipeline_updated_utc;
  textEl.textContent = scraped ? `SYNCED ${formatUtcDate(scraped).toUpperCase()}` : "LIVE SYNC";
  badge.title = [
    scraped ? `Last live scrape: ${scraped}` : null,
    updated ? `Pipeline built: ${updated}` : null,
    "Auto-refreshed daily via GitHub Actions",
  ]
    .filter(Boolean)
    .join(" · ");
}

function setupControls() {
  const searchEl = document.getElementById("globalSearch");
  searchEl.addEventListener("input", (e) => {
    state.search = e.target.value.trim().toLowerCase();
    renderProducts();
    renderLeadership();
    renderNetwork();
    renderLocations();
    if (window.lucide) lucide.createIcons();
  });

  // Department dropdown
  const deptSel = document.getElementById("deptFilter");
  const depts = [...new Set(INTEL.executives.map((e) => e.department))].sort();
  depts.forEach((d) => {
    const opt = document.createElement("option");
    opt.value = d;
    opt.textContent = d;
    deptSel.appendChild(opt);
  });
  deptSel.addEventListener("change", (e) => {
    state.department = e.target.value;
    renderLeadership();
    if (window.lucide) lucide.createIcons();
  });

  // Modal close handlers
  const modal = document.getElementById("execModal");
  document.getElementById("closeModalBtn").addEventListener("click", () => {
    modal.classList.add("hidden");
    modal.classList.remove("flex");
  });
  modal.addEventListener("click", (e) => {
    if (e.target === modal) {
      modal.classList.add("hidden");
      modal.classList.remove("flex");
    }
  });
}

function renderOverview() {
  const c = INTEL.company;
  document.getElementById("companyTitle").textContent = c.legal_name || c.name;
  document.getElementById("cikBadge").textContent = `SEC CIK: ${c.cik || "N/A"} · ${c.exchange || "NASDAQ"}`;
  document.getElementById("companySummary").textContent = c.ai_executive_summary;

  const socials = [
    { label: "Official Website", url: c.website, icon: "globe" },
    ...(c.social_links.linkedin ? [{ label: "LinkedIn", url: c.social_links.linkedin, icon: "linkedin" }] : []),
    ...(c.social_links.twitter ? [{ label: "X / Twitter", url: c.social_links.twitter, icon: "twitter" }] : []),
    ...(c.social_links.youtube ? [{ label: "YouTube", url: c.social_links.youtube, icon: "youtube" }] : []),
    ...(c.social_links.facebook ? [{ label: "Facebook", url: c.social_links.facebook, icon: "facebook" }] : []),
  ];
  document.getElementById("socialLinks").innerHTML = socials
    .map(
      (s) => `
      <a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer"
         class="inline-flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-cyan-400 hover:text-cyan-300">
        <i data-lucide="${s.icon}" class="h-3.5 w-3.5"></i> ${esc(s.label)}
      </a>`
    )
    .join("");

  const identityRows = [
    ["Legal Name", c.legal_name],
    ["Ticker / Exchange", `${c.ticker} (${c.exchange})`],
    ["SIC Classification", c.sic_description || "Prepackaged Software (7372)"],
    ["Headquarters", c.headquarters],
    ["Founded", `${c.founded_year} (${c.founded_location})`],
    ["Business Pillars", (c.business_pillars || []).join(" · ")],
  ];
  document.getElementById("identityGrid").innerHTML = identityRows
    .map(
      ([k, v]) => `
      <div class="flex items-start justify-between gap-3 border-b border-slate-800/80 pb-1.5 last:border-0 last:pb-0">
        <dt class="text-slate-400">${esc(k)}</dt>
        <dd class="text-right font-medium text-slate-200">${esc(v)}</dd>
      </div>`
    )
    .join("");

  const kpis = [
    { label: "2025 Revenue", val: c.revenue_reported || "N/A", tag: "REPORTED", color: "text-cyan-300" },
    { label: "2025 Net Income", val: c.net_income_reported || "N/A", tag: "GAAP PROFITABLE", color: "text-emerald-300" },
    { label: "Global Workforce", val: c.employee_count_reported || "N/A", tag: "REPORTED", color: "text-blue-300" },
    { label: "Leadership & Board", val: `${INTEL.executives.length} Profiles`, tag: "DEDUPLICATED", color: "text-purple-300" },
    { label: "Global Offices", val: `${INTEL.locations.length} Hubs`, tag: "3 REGIONS", color: "text-amber-300" },
    { label: "Product Suite", val: `${INTEL.products.length} Solutions`, tag: "EX · CX · CRM", color: "text-pink-300" },
  ];
  document.getElementById("kpiStrip").innerHTML = kpis
    .map(
      (k) => `
      <div class="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5">
        <div class="flex items-center justify-between gap-1">
          <span class="text-[11px] text-slate-400">${esc(k.label)}</span>
          <span class="rounded bg-slate-800/90 px-1.5 py-0.5 font-mono text-[9px] text-slate-300">${esc(k.tag)}</span>
        </div>
        <div class="mt-1.5 text-base font-bold ${k.color}">${esc(k.val)}</div>
      </div>`
    )
    .join("");

  const valueSteps = [
    { step: "01", title: "ITSM & EX Core", desc: "Freshservice, ITAM & Device42 discovery modernize IT & employee workflows." },
    { step: "02", title: "Omnichannel CX", desc: "Freshdesk Omni, Freshchat & Freshcaller unify support across web, voice & social." },
    { step: "03", title: "AI-First Revenue", desc: "Freshsales & Freshmarketer automate pipeline, CRM & lifecycle campaigns." },
    { step: "04", title: "Global Delivery", desc: "12 offices across US, India, Europe & Australia serve worldwide enterprise clients." },
    { step: "05", title: "Partner Scale", desc: "500+ channel & 400+ technology partners amplify reach across 80+ countries." },
  ];
  document.getElementById("valueChain").innerHTML = valueSteps
    .map(
      (s) => `
      <div class="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
        <span class="font-mono text-[10px] font-bold text-cyan-400">STEP ${s.step}</span>
        <h3 class="mt-1 text-xs font-bold text-white">${esc(s.title)}</h3>
        <p class="mt-1 text-[11px] leading-relaxed text-slate-400">${esc(s.desc)}</p>
      </div>`
    )
    .join("");

  document.getElementById("secFilingsList").innerHTML = (c.recent_sec_filings || [])
    .map(
      (f) => `
      <div class="flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/75 px-3 py-2">
        <span class="rounded bg-purple-500/15 px-2 py-0.5 font-mono text-[11px] font-bold text-purple-300">${esc(f.form)}</span>
        <span class="font-mono text-slate-300">${esc(f.filing_date)}</span>
      </div>`
    )
    .join("");
}

function renderProducts() {
  const categories = ["ALL", ...new Set(INTEL.products.map((p) => p.category))];
  document.getElementById("productFilterPills").innerHTML = categories
    .map((cat) => {
      const active = state.productCategory === cat;
      return `<button data-cat="${esc(cat)}" class="prod-pill rounded-lg border px-3 py-1 text-xs font-medium transition ${
        active
          ? "border-cyan-400/60 bg-cyan-500/15 text-cyan-300"
          : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
      }">${esc(cat)}</button>`;
    })
    .join("");

  document.querySelectorAll(".prod-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.productCategory = btn.dataset.cat;
      renderProducts();
      if (window.lucide) lucide.createIcons();
    });
  });

  const filtered = INTEL.products.filter(
    (p) =>
      (state.productCategory === "ALL" || p.category === state.productCategory) &&
      matchesSearch(`${p.name} ${p.category} ${p.description}`)
  );

  const badgeColors = {
    EX: "border-purple-500/40 bg-purple-500/10 text-purple-300",
    CX: "border-cyan-500/40 bg-cyan-500/10 text-cyan-300",
    CRM: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  };

  document.getElementById("productsGrid").innerHTML =
    filtered.length === 0
      ? `<div class="col-span-full rounded-xl border border-slate-800 p-6 text-center text-xs text-slate-400">No products match the current filter.</div>`
      : filtered
          .map(
            (p) => `
        <a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer"
           class="glass-card group flex flex-col justify-between rounded-xl p-4 transition">
          <div>
            <div class="flex items-center justify-between gap-2">
              <span class="rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${badgeColors[p.category_code] || "border-slate-700 text-slate-300"}">
                ${esc(p.category_code)} · ${esc(p.category)}
              </span>
              <i data-lucide="arrow-up-right" class="h-3.5 w-3.5 text-slate-500 transition group-hover:text-cyan-300"></i>
            </div>
            <h3 class="mt-2.5 text-base font-bold text-white group-hover:text-cyan-300">${esc(p.name)}</h3>
            <p class="mt-1 text-xs leading-relaxed text-slate-400">${esc(p.description)}</p>
          </div>
        </a>`
          )
          .join("");
}

function renderLeadership() {
  const tiers = ["ALL", "C-Suite", "Board of Directors", "Founder"];
  document.getElementById("leaderTierPills").innerHTML = tiers
    .map((t) => {
      const count = t === "ALL" ? INTEL.executives.length : INTEL.executives.filter((e) => e.role_tier === t).length;
      const active = state.leaderTier === t;
      return `<button data-tier="${esc(t)}" class="tier-pill rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
        active
          ? "border-cyan-400/60 bg-cyan-500/15 text-cyan-300"
          : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
      }">${esc(t)} (${count})</button>`;
    })
    .join("");

  document.querySelectorAll(".tier-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.leaderTier = btn.dataset.tier;
      renderLeadership();
      if (window.lucide) lucide.createIcons();
    });
  });

  // 2-Tier Hierarchy Strip
  const tier1 = INTEL.executives.filter((e) => e.is_founder || e.title.toLowerCase().includes("ceo") || e.title.toLowerCase().includes("chairperson"));
  const tier2 = INTEL.executives.filter((e) => !tier1.some((t) => t.id === e.id));
  document.getElementById("hierarchyTree").innerHTML = `
    <div>
      <div class="mb-2 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-400">Tier 1 · Founders, Chief Executive &amp; Board Chair</div>
      <div class="flex flex-wrap gap-2">
        ${tier1
          .map(
            (e) => `<button data-exec-id="${esc(e.id)}" class="open-exec-btn rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-left text-xs transition hover:border-cyan-400">
              <div class="font-bold text-white">${esc(e.name)}</div>
              <div class="text-[10px] text-cyan-300">${esc(e.title)}</div>
            </button>`
          )
          .join("")}
      </div>
    </div>
    <div class="border-t border-slate-800/80 pt-3">
      <div class="mb-2 font-mono text-[10px] font-bold uppercase tracking-wider text-purple-400">Tier 2 · Functional C-Suite &amp; Independent Directors</div>
      <div class="flex flex-wrap gap-2">
        ${tier2
          .map(
            (e) => `<button data-exec-id="${esc(e.id)}" class="open-exec-btn rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-left text-xs transition hover:border-purple-400">
              <div class="font-semibold text-slate-100">${esc(e.name)}</div>
              <div class="text-[10px] text-slate-400">${esc(e.department)}</div>
            </button>`
          )
          .join("")}
      </div>
    </div>`;

  // Filtered executive cards
  const filtered = INTEL.executives.filter(
    (e) =>
      (state.leaderTier === "ALL" || e.role_tier === state.leaderTier) &&
      (state.department === "ALL" || e.department === state.department) &&
      matchesSearch(`${e.name} ${e.title} ${e.department} ${e.prior_companies.join(" ")} ${e.education.join(" ")}`)
  );

  document.getElementById("leadersGrid").innerHTML =
    filtered.length === 0
      ? `<div class="col-span-full rounded-xl border border-slate-800 p-6 text-center text-xs text-slate-400">No leaders match the selected filters.</div>`
      : filtered
          .map((e) => {
            const avatar = e.image_url
              ? `<img src="${esc(e.image_url)}" alt="${esc(e.name)}" class="h-12 w-12 rounded-xl object-cover border border-slate-700" loading="lazy" />`
              : `<div class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-slate-700 bg-gradient-to-br from-slate-800 to-slate-900 font-mono text-sm font-bold text-cyan-300">${initials(e.name)}</div>`;

            const tierBadge =
              e.role_tier === "C-Suite"
                ? "bg-cyan-500/15 text-cyan-300 border-cyan-500/30"
                : e.role_tier === "Founder"
                ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                : "bg-purple-500/15 text-purple-300 border-purple-500/30";

            return `
            <div class="glass-card flex flex-col justify-between rounded-2xl p-4 transition">
              <div>
                <div class="flex items-start gap-3">
                  ${avatar}
                  <div class="min-w-0 flex-1">
                    <div class="flex flex-wrap items-center gap-1.5">
                      <span class="rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${tierBadge}">${esc(e.role_tier)}</span>
                      <span class="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">${esc(e.department)}</span>
                    </div>
                    <h3 class="mt-1.5 truncate text-base font-bold text-white">${esc(e.name)}</h3>
                    <p class="text-xs font-medium text-cyan-300/90">${esc(e.title)}</p>
                  </div>
                </div>
                <p class="mt-3 line-clamp-3 text-xs leading-relaxed text-slate-300">${esc(e.ai_summary)}</p>
                ${
                  e.prior_companies.length
                    ? `<div class="mt-3 flex flex-wrap gap-1">${e.prior_companies
                        .slice(0, 4)
                        .map((pc) => `<span class="rounded bg-slate-800/90 px-2 py-0.5 text-[10px] text-slate-300">Past: ${esc(pc)}</span>`)
                        .join("")}</div>`
                    : ""
                }
              </div>

              <div class="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-3">
                <button data-exec-id="${esc(e.id)}" class="open-exec-btn inline-flex items-center gap-1 text-xs font-semibold text-cyan-300 hover:text-cyan-200">
                  <i data-lucide="user-check" class="h-3.5 w-3.5"></i> Inspect Bio
                </button>
                ${
                  e.linkedin_url
                    ? `<a href="${esc(e.linkedin_url)}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 text-xs text-slate-300 hover:text-white">
                        <i data-lucide="linkedin" class="h-3.5 w-3.5 text-blue-400"></i> LinkedIn
                      </a>`
                    : `<span class="font-mono text-[10px] text-amber-400/90">No Public LinkedIn</span>`
                }
              </div>
            </div>`;
          })
          .join("");

  document.querySelectorAll(".open-exec-btn").forEach((btn) => {
    btn.addEventListener("click", () => openExecModal(btn.dataset.execId));
  });
}

function openExecModal(execId) {
  const e = INTEL.executives.find((x) => x.id === execId);
  if (!e) return;

  const avatar = e.image_url
    ? `<img src="${esc(e.image_url)}" alt="${esc(e.name)}" class="h-16 w-16 rounded-2xl object-cover border border-slate-700" />`
    : `<div class="flex h-16 w-16 items-center justify-center rounded-2xl border border-slate-700 bg-slate-800 font-mono text-lg font-bold text-cyan-300">${initials(e.name)}</div>`;

  document.getElementById("execModalBody").innerHTML = `
    <div class="flex items-start gap-4 pr-8">
      ${avatar}
      <div>
        <div class="flex flex-wrap gap-1.5">
          <span class="rounded bg-cyan-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-cyan-300">${esc(e.role_tier)}</span>
          <span class="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">${esc(e.provenance)}</span>
        </div>
        <h3 class="mt-1.5 text-xl font-bold text-white">${esc(e.name)}</h3>
        <p class="text-sm text-cyan-300">${esc(e.title)} · ${esc(e.department)}</p>
      </div>
    </div>

    <div class="mt-5 rounded-xl border border-cyan-500/25 bg-cyan-500/5 p-3.5">
      <div class="font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-400">AI Grounded Summary</div>
      <p class="mt-1 text-xs leading-relaxed text-slate-200">${esc(e.ai_summary)}</p>
    </div>

    <div class="mt-4 space-y-3 text-xs">
      <div>
        <div class="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-400">Full Official / Verified Biography</div>
        <p class="mt-1 whitespace-pre-line leading-relaxed text-slate-300">${esc(e.bio)}</p>
      </div>
      ${
        e.prior_companies.length
          ? `<div>
              <div class="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-400">Prior Organizations Mentioned</div>
              <div class="mt-1.5 flex flex-wrap gap-1.5">${e.prior_companies
                .map((p) => `<span class="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-slate-200">${esc(p)}</span>`)
                .join("")}</div>
            </div>`
          : ""
      }
      ${
        e.education.length
          ? `<div>
              <div class="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-400">Education &amp; Credentials</div>
              <ul class="mt-1 list-disc space-y-1 pl-4 text-slate-300">${e.education.map((ed) => `<li>${esc(ed)}</li>`).join("")}</ul>
            </div>`
          : ""
      }
      <div class="flex flex-wrap items-center gap-3 border-t border-slate-800 pt-3">
        ${
          e.linkedin_url
            ? `<a href="${esc(e.linkedin_url)}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 font-semibold text-white hover:bg-blue-500">
                <i data-lucide="linkedin" class="h-3.5 w-3.5"></i> Open LinkedIn Profile
              </a>`
            : ""
        }
        <a href="${esc(e.source_url)}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-slate-200 hover:border-cyan-400">
          <i data-lucide="external-link" class="h-3.5 w-3.5"></i> Verify Source URL
        </a>
      </div>
    </div>`;

  const modal = document.getElementById("execModal");
  modal.classList.remove("hidden");
  modal.classList.add("flex");
  if (window.lucide) lucide.createIcons();
}

function renderNetwork() {
  const types = ["ALL", "Investor", "Acquisition", "Strategic Partner"];
  document.getElementById("networkFilterPills").innerHTML = types
    .map((t) => {
      const active = state.networkType === t;
      return `<button data-ntype="${esc(t)}" class="net-pill rounded-lg border px-3 py-1 text-xs font-medium transition ${
        active
          ? "border-purple-400/60 bg-purple-500/15 text-purple-300"
          : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
      }">${esc(t)}</button>`;
    })
    .join("");

  document.querySelectorAll(".net-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.networkType = btn.dataset.ntype;
      renderNetwork();
    });
  });

  document.getElementById("partnerStatsGrid").innerHTML = (INTEL.company.partner_stats || [])
    .map(
      (st) => `
      <div class="glass-card rounded-xl p-3">
        <div class="text-lg font-extrabold text-purple-300">${esc(st.value)}</div>
        <div class="text-[11px] text-slate-400">${esc(st.label)}</div>
      </div>`
    )
    .join("");

  const filtered = INTEL.network_entities.filter(
    (n) =>
      (state.networkType === "ALL" || n.entity_type === state.networkType) &&
      matchesSearch(`${n.name} ${n.entity_type} ${n.relationship_detail}`)
  );

  const typeBadge = {
    Investor: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
    Acquisition: "border-amber-500/40 bg-amber-500/10 text-amber-300",
    "Strategic Partner": "border-purple-500/40 bg-purple-500/10 text-purple-300",
  };

  document.getElementById("networkCardsList").innerHTML = filtered
    .map(
      (n) => `
      <div class="rounded-xl border border-slate-800 bg-slate-950/80 p-3">
        <div class="flex items-center justify-between gap-2">
          <span class="text-sm font-bold text-white">${esc(n.name)}</span>
          <span class="rounded border px-2 py-0.5 font-mono text-[10px] ${typeBadge[n.entity_type] || "border-slate-700 text-slate-300"}">${esc(n.entity_type)}</span>
        </div>
        <p class="mt-1 text-xs text-slate-400">${esc(n.relationship_detail)}</p>
        <div class="mt-1.5 flex items-center justify-between text-[10px] text-slate-500">
          <span>${esc(n.year_or_stage || "")}</span>
          <a href="${esc(n.source_url)}" target="_blank" rel="noopener noreferrer" class="text-cyan-400 hover:underline">Source ↗</a>
        </div>
      </div>`
    )
    .join("");

  // ECharts Force Network Graph
  if (!window.echarts) return;
  if (!charts.network) charts.network = echarts.init(document.getElementById("networkGraphChart"));

  const categories = [
    { name: "Core Company", itemStyle: { color: "#22d3ee" } },
    { name: "Investor", itemStyle: { color: "#34d399" } },
    { name: "Acquisition", itemStyle: { color: "#fbbf24" } },
    { name: "Strategic Partner", itemStyle: { color: "#a78bfa" } },
    { name: "Key People", itemStyle: { color: "#60a5fa" } },
  ];

  const catIndex = {
    "Core Company": 0,
    Investor: 1,
    Acquisition: 2,
    "Strategic Partner": 3,
    "Key People": 4,
  };

  const nodesMap = new Map();
  nodesMap.set("Freshworks Inc.", { name: "Freshworks Inc.", category: 0, symbolSize: 44 });
  ["Girish Mathrubootham", "Shan Krishnasamy", "Dennis Woodside", "Sameer Gandhi"].forEach((p) => {
    nodesMap.set(p, { name: p, category: 4, symbolSize: 24 });
  });

  INTEL.network_entities.forEach((n) => {
    if (state.networkType === "ALL" || n.entity_type === state.networkType) {
      nodesMap.set(n.name, { name: n.name, category: catIndex[n.entity_type] ?? 3, symbolSize: 26 });
    }
  });

  const links = INTEL.network_edges
    .filter((ed) => nodesMap.has(ed.source) && nodesMap.has(ed.target))
    .map((ed) => ({
      source: ed.source,
      target: ed.target,
      value: ed.relation,
      lineStyle: { color: "#475569", width: 1.5, curveness: 0.1 },
    }));

  charts.network.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "item",
      backgroundColor: "#0f172a",
      borderColor: "#334155",
      textStyle: { color: "#e2e8f0", fontSize: 12 },
      formatter: (p) => (p.dataType === "edge" ? `${p.data.source} → ${p.data.target}<br/><b>${p.data.value}</b>` : `<b>${p.name}</b>`),
    },
    legend: {
      data: categories.map((c) => c.name),
      textStyle: { color: "#94a3b8", fontSize: 11 },
      bottom: 0,
    },
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        categories,
        data: [...nodesMap.values()],
        links,
        label: { show: true, position: "right", color: "#e2e8f0", fontSize: 10 },
        force: { repulsion: 260, edgeLength: [75, 130] },
      },
    ],
  });
}

function renderAnalytics() {
  if (!window.echarts) return;
  const themeTooltip = { backgroundColor: "#0f172a", borderColor: "#334155", textStyle: { color: "#f1f5f9", fontSize: 12 } };

  // 1. Department Donut
  const deptCounts = {};
  INTEL.executives.forEach((e) => {
    deptCounts[e.department] = (deptCounts[e.department] || 0) + 1;
  });
  charts.dept = charts.dept || echarts.init(document.getElementById("deptChart"));
  charts.dept.setOption({
    tooltip: { ...themeTooltip, trigger: "item" },
    legend: { bottom: 0, textStyle: { color: "#94a3b8", fontSize: 11 } },
    series: [
      {
        type: "pie",
        radius: ["45%", "72%"],
        center: ["50%", "44%"],
        itemStyle: { borderRadius: 6, borderColor: "#060a12", borderWidth: 2 },
        label: { color: "#cbd5e1", fontSize: 11, formatter: "{b}: {c}" },
        data: Object.entries(deptCounts).map(([name, value]) => ({ name, value })),
      },
    ],
  });

  // 2. Top Prior Companies
  const priorCounts = {};
  INTEL.executives.forEach((e) => {
    (e.prior_companies || []).forEach((co) => {
      priorCounts[co] = (priorCounts[co] || 0) + 1;
    });
  });
  const topPrior = Object.entries(priorCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 10)
    .reverse();

  charts.prior = charts.prior || echarts.init(document.getElementById("priorCoChart"));
  charts.prior.setOption({
    tooltip: { ...themeTooltip, trigger: "axis" },
    grid: { left: 115, right: 24, top: 16, bottom: 28 },
    xAxis: { type: "value", minInterval: 1, splitLine: { lineStyle: { color: "#1e293b" } }, axisLabel: { color: "#94a3b8" } },
    yAxis: { type: "category", data: topPrior.map((x) => x[0]), axisLabel: { color: "#e2e8f0", fontSize: 11 } },
    series: [
      {
        type: "bar",
        data: topPrior.map((x) => x[1]),
        barWidth: 14,
        itemStyle: { color: "#22d3ee", borderRadius: [0, 6, 6, 0] },
      },
    ],
  });

  // 3. Location Distribution by Country & Region
  const countryCounts = {};
  INTEL.locations.forEach((l) => {
    countryCounts[l.country] = (countryCounts[l.country] || 0) + 1;
  });
  const sortedCountries = Object.entries(countryCounts).sort((a, b) => b[1] - a[1]);
  charts.loc = charts.loc || echarts.init(document.getElementById("locationChart"));
  charts.loc.setOption({
    tooltip: { ...themeTooltip, trigger: "axis" },
    grid: { left: 40, right: 20, top: 20, bottom: 45 },
    xAxis: { type: "category", data: sortedCountries.map((x) => x[0]), axisLabel: { color: "#cbd5e1", fontSize: 11, rotate: 18 } },
    yAxis: { type: "value", minInterval: 1, splitLine: { lineStyle: { color: "#1e293b" } }, axisLabel: { color: "#94a3b8" } },
    series: [
      {
        type: "bar",
        data: sortedCountries.map((x) => x[1]),
        barWidth: 26,
        itemStyle: { color: "#34d399", borderRadius: [6, 6, 0, 0] },
      },
    ],
  });

  // 4. Portfolio & Network Composition
  const catCounts = {};
  INTEL.products.forEach((p) => (catCounts[p.category] = (catCounts[p.category] || 0) + 1));
  INTEL.network_entities.forEach((n) => (catCounts[n.entity_type] = (catCounts[n.entity_type] || 0) + 1));
  const entries = Object.entries(catCounts);

  charts.port = charts.port || echarts.init(document.getElementById("portfolioChart"));
  charts.port.setOption({
    tooltip: { ...themeTooltip, trigger: "axis" },
    grid: { left: 135, right: 24, top: 16, bottom: 28 },
    xAxis: { type: "value", minInterval: 1, splitLine: { lineStyle: { color: "#1e293b" } }, axisLabel: { color: "#94a3b8" } },
    yAxis: { type: "category", data: entries.map((x) => x[0]), axisLabel: { color: "#e2e8f0", fontSize: 11 } },
    series: [
      {
        type: "bar",
        data: entries.map((x) => x[1]),
        barWidth: 16,
        itemStyle: { color: "#a78bfa", borderRadius: [0, 6, 6, 0] },
      },
    ],
  });
}

function renderLocations() {
  const regions = ["ALL", "Americas", "APAC", "EMEA"];
  document.getElementById("regionFilterPills").innerHTML = regions
    .map((r) => {
      const active = state.region === r;
      return `<button data-reg="${esc(r)}" class="reg-pill rounded-lg border px-3 py-1 text-xs font-medium transition ${
        active
          ? "border-emerald-400/60 bg-emerald-500/15 text-emerald-300"
          : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
      }">${esc(r)}</button>`;
    })
    .join("");

  document.querySelectorAll(".reg-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.region = btn.dataset.reg;
      renderLocations();
      if (window.lucide) lucide.createIcons();
    });
  });

  const filtered = INTEL.locations.filter(
    (l) =>
      (state.region === "ALL" || l.region === state.region) &&
      matchesSearch(`${l.office_name} ${l.city} ${l.country} ${l.address}`)
  );

  // Render SVG pins
  const pinsLayer = document.getElementById("mapPinsLayer");
  pinsLayer.innerHTML = filtered
    .filter((l) => l.latitude != null && l.longitude != null)
    .map((l) => {
      const { x, y } = projectCoords(l.latitude, l.longitude);
      const selected = l.id === state.selectedOfficeId;
      const color = l.is_hq ? "#22d3ee" : l.city === "Chennai" ? "#fbbf24" : "#34d399";
      return `
      <g class="office-pin" data-office-id="${esc(l.id)}" transform="translate(${x.toFixed(1)}, ${y.toFixed(1)})">
        ${selected ? `<circle r="13" fill="${color}" fill-opacity="0.22" stroke="${color}" stroke-width="1.5" />` : ""}
        <circle r="${selected ? 6.5 : 5}" fill="${color}" stroke="#060a12" stroke-width="1.5" />
        <text x="8" y="3" fill="#e2e8f0" font-size="9" font-family="monospace">${esc(l.city)}</text>
      </g>`;
    })
    .join("");

  document.querySelectorAll(".office-pin").forEach((g) => {
    g.addEventListener("click", () => {
      state.selectedOfficeId = g.dataset.officeId;
      renderLocations();
      if (window.lucide) lucide.createIcons();
    });
  });

  // Inspector panel
  const activeOffice = filtered.find((l) => l.id === state.selectedOfficeId) || filtered[0] || INTEL.locations[0];
  if (activeOffice) {
    state.selectedOfficeId = activeOffice.id;
    const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(activeOffice.address)}`;
    document.getElementById("officeInspector").innerHTML = `
      <div class="flex items-center justify-between">
        <span class="font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-400">${esc(activeOffice.region)} OFFICE</span>
        ${activeOffice.is_hq ? `<span class="rounded bg-cyan-500/20 px-2 py-0.5 font-mono text-[10px] font-bold text-cyan-300">GLOBAL HQ</span>` : ""}
      </div>
      <h3 class="mt-2 text-lg font-bold text-white">${esc(activeOffice.office_name)}</h3>
      <p class="mt-1 text-xs text-slate-400">${esc(activeOffice.city)}, ${esc(activeOffice.country)}</p>
      <div class="mt-3 space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3 text-xs">
        <div class="text-slate-300">${esc(activeOffice.address)}</div>
        <div class="font-mono text-[11px] ${activeOffice.phone ? "text-emerald-300" : "text-amber-400/90"}">
          Tel: ${esc(activeOffice.phone || "Not published on official card")}
        </div>
      </div>
      <a href="${mapsUrl}" target="_blank" rel="noopener noreferrer"
         class="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-emerald-600/90 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-500">
        <i data-lucide="map-pin" class="h-3.5 w-3.5"></i> Open in Google Maps
      </a>`;
  }

  document.getElementById("officeQuickList").innerHTML = filtered
    .map(
      (l) => `
      <button data-office-id="${esc(l.id)}" class="quick-office-btn flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs transition ${
        l.id === state.selectedOfficeId ? "bg-emerald-500/15 text-emerald-300" : "text-slate-300 hover:bg-slate-800/70"
      }">
        <span class="font-medium">${esc(l.office_name)}</span>
        <span class="font-mono text-[10px] text-slate-400">${esc(l.region)}</span>
      </button>`
    )
    .join("");

  document.querySelectorAll(".quick-office-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedOfficeId = btn.dataset.officeId;
      renderLocations();
      if (window.lucide) lucide.createIcons();
    });
  });
}

function renderAudit() {
  const a = INTEL.audit;
  const okSources = (a.source_manifest || []).filter((s) => s.ok).length;

  const scrapedLabel = a.last_scraped_utc ? formatUtcDate(a.last_scraped_utc) : "Official HTML + Wiki + SEC EDGAR";
  const summaryCards = [
    { label: "Sources Collected", val: `${okSources}/${(a.source_manifest || []).length}`, sub: `Last scraped: ${scrapedLabel}` },
    { label: "Field Completeness", val: `${a.completeness_score_pct}%`, sub: `${a.missing_findings.length} transparent gaps flagged` },
    { label: "Deduplication", val: `${a.duplicates_removed} Merged`, sub: `${a.raw_executive_records} raw → ${a.deduplicated_executive_records} unique` },
    { label: "AI Processing Mode", val: "Grounded NLP", sub: a.ai_mode },
  ];
  document.getElementById("auditSummaryCards").innerHTML = summaryCards
    .map(
      (c) => `
      <div class="glass-card rounded-xl p-4">
        <div class="text-xs text-slate-400">${esc(c.label)}</div>
        <div class="mt-1 text-xl font-extrabold text-white">${esc(c.val)}</div>
        <div class="mt-1 text-[11px] text-slate-400">${esc(c.sub)}</div>
      </div>`
    )
    .join("");

  document.getElementById("sourceManifestTable").innerHTML = `
    <table class="w-full text-left">
      <thead class="border-b border-slate-800 text-[10px] uppercase text-slate-400">
        <tr><th class="py-2">File</th><th class="py-2">Type</th><th class="py-2">Status</th><th class="py-2">Size</th></tr>
      </thead>
      <tbody class="divide-y divide-slate-800/60">
        ${(a.source_manifest || [])
          .map(
            (s) => `
          <tr>
            <td class="py-2 font-mono text-slate-200"><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" class="hover:text-cyan-300">${esc(s.file)}</a></td>
            <td class="py-2 text-slate-400">${esc(s.source_type)}</td>
            <td class="py-2"><span class="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">${s.ok ? `HTTP ${s.status}` : "ERR"}</span></td>
            <td class="py-2 font-mono text-slate-400">${s.bytes ? `${(s.bytes / 1024).toFixed(1)} KB` : "-"}</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;

  document.getElementById("missingFieldsTable").innerHTML = `
    <table class="w-full text-left">
      <thead class="border-b border-slate-800 text-[10px] uppercase text-slate-400">
        <tr><th class="py-2">Record</th><th class="py-2">Missing Field</th><th class="py-2">Note</th></tr>
      </thead>
      <tbody class="divide-y divide-slate-800/60">
        ${(a.missing_findings || [])
          .map(
            (f) => `
          <tr>
            <td class="py-2 font-medium text-slate-200">${esc(f.record_name)}</td>
            <td class="py-2"><span class="rounded ${f.severity === "Warning" ? "bg-amber-500/15 text-amber-300" : "bg-slate-800 text-slate-300"} px-1.5 py-0.5 font-mono text-[10px]">${esc(f.missing_field)}</span></td>
            <td class="py-2 text-slate-400">${esc(f.note)}</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

init().catch((err) => {
  console.error(err);
  document.body.innerHTML = `<div class="p-8 text-center text-red-400">Error loading intelligence data: ${err.message}</div>`;
});
