// ProofBeforePromise decision room.
// Every decision value, quote, ID, rule, condition, fingerprint, and limitation is rendered
// verbatim from /api/report (and the recorded run from /api/run). The script only adds
// labels and derives display states from booleans; it never rewrites report text.
// All text is inserted with textContent, never as HTML.

const state = { report: null, status: "all", severity: "all", query: "" };

const el = (id) => document.getElementById(id);
const slug = (value) => String(value || "unknown").toLowerCase().replaceAll("_", "-").replaceAll(" ", "-");

const EFFECT_LABELS = {
  contradicts: "Contradicts",
  weakens: "Weakens",
  supports: "Supports",
  partially_supports: "Partially supports",
  context: "Context",
  meets: "Meets",
  partially_meets: "Partially meets",
  conflicts: "Conflicts",
};
const ABSENCE_LABELS = {
  documented_absence: "Documented absence",
  not_supplied: "Exists, not supplied",
  not_in_record: "Not in the record",
};
const PERSPECTIVE_LABELS = { advocate: "Advocate", skeptic: "Skeptic", decision_officer: "Decision officer" };

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined && text !== null) element.textContent = String(text);
  return element;
}

function add(parent, tag, text, className) {
  const element = node(tag, text, className);
  parent.appendChild(element);
  return element;
}

function badge(text, kind, label = text) {
  return node("span", label, `badge ${kind}-${slug(text)}`);
}

function addFact(list, term, ...details) {
  const wrap = add(list, "div", null, "fact");
  add(wrap, "dt", term);
  const dd = add(wrap, "dd");
  details.filter((d) => d !== undefined && d !== null && d !== "").forEach((detail) => {
    dd.appendChild(detail instanceof Node ? detail : node("span", detail, "fact-line"));
  });
  return dd;
}

function quoteWithSource(quote, source) {
  const fragment = document.createDocumentFragment();
  fragment.appendChild(node("q", quote, "quote"));
  if (source) fragment.appendChild(node("span", ` (${source})`, "source"));
  return fragment;
}

// ------------------------------------------------------------------ decision (first screen)

function renderDecision(report) {
  const { meta, decision, executive_summary: summary, integrity, metrics } = report;
  el("case-line").textContent = `AI vendor review · Case ${meta.case_id}`;
  el("vendor-line").textContent = `${meta.vendor} · ${meta.use_case}`;
  el("recommendation").textContent = decision.recommendation;
  // Beside the headline, so a conditional recommendation is never read as "go ahead now".
  const pilotLine = el("pilot-line");
  pilotLine.replaceChildren(
    badge(decision.pilot_may_start ? "ready" : "blocked", "state", decision.pilot_may_start ? "Pilot may start" : "Pilot cannot start yet"),
    node("span", ` ${decision.pilot_status}`));
  el("headline").textContent = summary.headline;
  el("permitted-scope").textContent = decision.permitted_scope;
  el("prohibited-scope").textContent = decision.prohibited_scope;
  el("footer-notice").textContent = meta.notice;

  const status = el("status-list");
  status.replaceChildren();
  addFact(status, "Pilot",
    badge(decision.pilot_may_start ? "ready" : "blocked", "state", decision.pilot_may_start ? "May start" : "Cannot start yet"),
    decision.pilot_status);
  addFact(status, "Production",
    badge(decision.production_gates_cleared ? "ready" : "blocked", "state",
      decision.production_gates_cleared ? "Gates cleared — needs human approval" : "Blocked"),
    decision.production_status);
  addFact(status, "Evidence integrity",
    badge(integrity.status === "PASS" ? "pass" : "fail", "state", integrity.status),
    `${integrity.citations_verified} of ${integrity.citations_checked} citations verified at their cited lines`);
  // risk_level is a fixed reviewer rating in the engine, not derived from evidence; say so.
  addFact(status, "Reviewer risk rating", badge(summary.risk_level, "risk"),
    "A fixed rating in the engine report, not computed from the evidence.",
    `${metrics.critical_gaps} critical claim gaps · ${metrics.missing_evidence} missing-evidence items`);
}

function conditionDetails(condition, parent) {
  const facts = add(parent, "dl", null, "condition-facts");
  addFact(facts, "Owner", condition.owner);
  addFact(facts, "Deadline", condition.deadline);
  addFact(facts, "Evidence required", condition.evidence_required);
  addFact(facts, "Accepted when", condition.acceptance_criterion);
  const closes = [
    condition.closes_controls?.length ? `Closes ${condition.closes_controls.join(", ")}` : "",
    condition.addresses_missing?.length ? `addresses ${condition.addresses_missing.join(", ")}` : "",
  ].filter(Boolean).join("; ");
  if (closes) addFact(facts, "Resolves", closes);
}

function renderNextActions(report) {
  const { decision } = report;
  el("pilot-status-detail").textContent = decision.pilot_status;
  const blocking = new Set(decision.pilot_blocked_by);
  const list = el("pilot-gates");
  list.replaceChildren();
  decision.conditions.filter((c) => c.phase === "before_pilot").forEach((condition) => {
    const item = add(list, "li", null, "gate-card");
    const top = add(item, "div", null, "gate-top");
    add(top, "span", condition.id, "gate-id");
    top.appendChild(blocking.has(condition.id)
      ? badge("blocked", "state", "Open — blocks the pilot")
      : badge("ready", "state", "Satisfied"));
    add(item, "h3", condition.condition);
    conditionDetails(condition, item);
  });
  const r06 = decision.rules.find((rule) => rule.id === "R-06");
  el("approval-rule").textContent = r06 ? `${r06.id}: ${r06.rule}` : "";
  el("approval-notice").textContent = report.meta.notice;
}

function renderMetrics(report) {
  const { metrics } = report;
  const controls = report.policy_controls;
  const failing = controls.filter((c) => c.outcome !== "PASS").length;
  const items = [
    [metrics.claims, "vendor claims assessed"],
    [`${metrics.fully_substantiated_pct}%`, "fully substantiated by the record"],
    [metrics.critical_gaps, "critical claims contradicted or unsupported"],
    [metrics.missing_evidence, "pieces of evidence missing"],
    [`${failing} of ${controls.length}`, "policy controls not passing"],
  ];
  const list = el("metrics");
  list.replaceChildren();
  items.forEach(([value, label]) => {
    const item = add(list, "li", null, "metric");
    add(item, "strong", value);
    add(item, "span", label);
  });
}

// ------------------------------------------------------------------ claims

function evidenceParty(report) {
  return Object.fromEntries(report.evidence_register.map((e) => [e.evidence_id, e.party]));
}

function renderStatusCounts(report) {
  const list = el("status-counts");
  list.replaceChildren();
  Object.entries(report.metrics.status_counts).forEach(([status, count]) => {
    const item = add(list, "li");
    item.appendChild(badge(status, "status"));
    add(item, "span", ` ${count}`, "count");
  });
}

function renderClaim(claim, parties, missingById) {
  const fragment = el("claim-template").content.cloneNode(true);
  const card = fragment.querySelector(".claim-card");
  card.id = `claim-${claim.id}`;
  card.querySelector(".claim-id").textContent = claim.id;
  card.querySelector(".claim-category").textContent = claim.category;
  card.querySelector(".badges").append(badge(claim.status, "status"), badge(claim.materiality, "severity", `${claim.materiality} materiality`));
  card.querySelector(".claim-title").appendChild(node("q", claim.claim, "quote"));
  card.querySelector(".claim-source").textContent = `Vendor claim · ${claim.claim_source.source}`;
  card.querySelector(".claim-finding").textContent = claim.rationale;
  card.querySelector(".claim-confidence").textContent = `Reviewer confidence ${claim.confidence} (a heuristic, not a probability)`;

  const counts = {};
  claim.evidence.forEach((item) => { counts[item.effect] = (counts[item.effect] || 0) + 1; });
  const tally = Object.entries(counts).map(([effect, n]) => `${n} ${EFFECT_LABELS[effect]?.toLowerCase() || effect}`).join(", ");
  card.querySelector("summary").textContent = `Evidence trail: ${claim.evidence.length} item${claim.evidence.length === 1 ? "" : "s"} (${tally})`;

  const list = card.querySelector(".evidence-list");
  claim.evidence.forEach((item) => {
    const entry = add(list, "li", null, `evidence-item is-${slug(item.effect)}`);
    const head = add(entry, "div", null, "evidence-head");
    head.appendChild(badge(item.effect, "effect", EFFECT_LABELS[item.effect] || item.effect));
    add(head, "span", item.evidence_id, "evidence-id");
    const party = parties[item.evidence_id];
    if (party) add(head, "span", party === "vendor" ? "Vendor-authored" : "Buyer document", `party party-${party}`);
    const quote = add(entry, "blockquote", null, "evidence-quote");
    quote.appendChild(node("p", item.quote));
    add(entry, "p", item.source, "source");
  });

  const missing = card.querySelector(".claim-missing");
  if (claim.missing_evidence.length) {
    add(missing, "h4", "Missing evidence for this claim");
    const ul = add(missing, "ul", null, "plain-list");
    claim.missing_evidence.forEach((id) => {
      const entry = missingById[id];
      add(ul, "li", entry ? `${id} · ${entry.artifact} (${ABSENCE_LABELS[entry.absence_type] || entry.absence_type})` : id);
    });
  }
  card.querySelector(".claim-change").textContent = `Would change this assessment: ${claim.would_change_assessment}`;
  return fragment;
}

function filteredClaims() {
  const query = state.query.trim().toLowerCase();
  return state.report.claims.filter((claim) => {
    const text = [claim.id, claim.category, claim.claim, claim.rationale, claim.status,
      ...claim.evidence.flatMap((e) => [e.evidence_id, e.quote, e.source])].join(" ").toLowerCase();
    return (state.status === "all" || claim.status === state.status)
      && (state.severity === "all" || claim.materiality === state.severity)
      && (!query || text.includes(query));
  });
}

function renderClaims() {
  const report = state.report;
  const parties = evidenceParty(report);
  const missingById = Object.fromEntries(report.missing_evidence.map((m) => [m.id, m]));
  const claims = filteredClaims();
  const container = el("claim-list");
  container.replaceChildren();
  el("results-count").textContent = `Showing ${claims.length} of ${report.claims.length} claims`;
  if (!claims.length) {
    add(container, "p", "No claims match these filters. Clear the search or choose “All”.", "empty-state");
    return;
  }
  claims.forEach((claim) => container.appendChild(renderClaim(claim, parties, missingById)));
}

function populateFilters(claims) {
  [...new Set(claims.map((c) => c.status))].forEach((s) => el("status-filter").add(new Option(s, s)));
  [...new Set(claims.map((c) => c.materiality))].forEach((s) => el("severity-filter").add(new Option(s, s)));
}

// ------------------------------------------------------------------ registers and tables

function cell(row, label, ...parts) {
  const td = add(row, "td");
  td.dataset.label = label;  // column name, shown above the cell when tables stack on small screens
  parts.filter((p) => p !== undefined && p !== null && p !== "").forEach((part) => {
    td.appendChild(part instanceof Node ? part : node("p", part));
  });
  return td;
}

function citedLine(prefix, quote, source) {
  const p = node("p", null, "cited");
  if (prefix) p.appendChild(node("strong", `${prefix} `));
  p.appendChild(quoteWithSource(quote, source));
  return p;
}

function renderMissing(entries) {
  const notes = [...new Set(entries.map((e) => e.effect_on_claims))];
  el("missing-intro").textContent = notes.join(" ");
  const body = el("missing-evidence");
  body.replaceChildren();
  entries.forEach((entry) => {
    const row = add(body, "tr");
    const head = add(row, "th");
    head.scope = "row";
    add(head, "p", `${entry.id} · ${entry.artifact}`, "row-title");
    add(head, "p", entry.why_it_matters);
    entry.citations.forEach((c) => head.appendChild(citedLine(c.evidence_id, c.quote, c.source)));
    cell(row, "Absence type", badge(entry.absence_type, "absence", ABSENCE_LABELS[entry.absence_type] || entry.absence_type));
    cell(row, "Owner and request", `Owner: ${entry.owner}`, `Request: ${entry.requested_evidence}`);
    cell(row, "Gate and impact", entry.gate ? `Gate ${entry.gate}` : "No gate", entry.impact);
  });
}

function renderControls(controls) {
  const counts = {};
  controls.forEach((c) => { counts[c.outcome] = (counts[c.outcome] || 0) + 1; });
  el("control-summary").textContent = `${controls.length} controls from the buyer's internal policy: `
    + Object.entries(counts).map(([k, v]) => `${v} ${k}`).join(", ")
    + ". These measure the buyer's policy only; they are not legal compliance findings.";
  const body = el("policy-controls");
  body.replaceChildren();
  controls.forEach((control) => {
    const row = add(body, "tr");
    const head = add(row, "th");
    head.scope = "row";
    add(head, "p", `${control.id} · ${control.title}`, "row-title");
    head.appendChild(citedLine("", control.requirement.quote, control.requirement.source));
    cell(row, "Outcome", badge(control.outcome, "outcome"));
    cell(row, "Evidence and gaps",
      ...control.findings.map((f) => citedLine(`${f.evidence_id} ${EFFECT_LABELS[f.effect] || f.effect}:`, f.quote, f.source)),
      control.gaps.length ? `Gaps: ${control.gaps.join(", ")}` : "",
      control.rationale);
    cell(row, "Closed by", control.closed_by.join(", ") || "—");
  });
}

// ------------------------------------------------------------------ conditions and rules

function renderConditions(decision) {
  el("policy-basis").replaceChildren(node("span", "Policy basis: "), quoteWithSource(decision.policy_basis.quote, decision.policy_basis.source));
  const blocked = new Set([...decision.pilot_blocked_by, ...decision.production_blocked_by]);
  [["before_pilot", "conditions-pilot"], ["before_production", "conditions-production"]].forEach(([phase, id]) => {
    const list = el(id);
    list.replaceChildren();
    decision.conditions.filter((c) => c.phase === phase).forEach((condition) => {
      const item = add(list, "li", null, "condition");
      const top = add(item, "div", null, "gate-top");
      add(top, "span", condition.id, "gate-id");
      top.appendChild(blocked.has(condition.id) ? badge("blocked", "state", "Open") : badge("ready", "state", "Satisfied"));
      add(item, "p", condition.condition, "condition-text");
      conditionDetails(condition, item);
    });
  });
  const stops = el("stop-conditions");
  stops.replaceChildren();
  decision.stop_conditions.forEach((s) => add(stops, "li", s));

  const applied = Object.fromEntries(decision.rules_applied.map((r) => [r.id, r.outcome]));
  const rules = el("decision-rules");
  rules.replaceChildren();
  decision.rules.forEach((rule) => {
    const item = add(rules, "li", null, applied[rule.id] ? "rule is-applied" : "rule");
    const top = add(item, "div", null, "gate-top");
    add(top, "span", rule.id, "gate-id");
    top.appendChild(applied[rule.id] ? badge("applied", "rule", "Applied") : badge("not-applied", "rule", "Not triggered"));
    add(item, "p", rule.rule);
    if (applied[rule.id]) add(item, "p", `Outcome: ${applied[rule.id]}`, "rule-outcome");
  });
}

// ------------------------------------------------------------------ perspectives and recorded run

function renderPerspectives(perspectives) {
  const container = el("perspective-list");
  container.replaceChildren();
  Object.entries(perspectives).forEach(([key, value]) => {
    const card = add(container, "article", null, `perspective perspective-${slug(key)}`);
    add(card, "p", PERSPECTIVE_LABELS[key] || key, "eyebrow");
    add(card, "h3", value.position);
    add(card, "p", value.argument);
    if (value.strongest_evidence?.length) add(card, "p", `Strongest evidence: ${value.strongest_evidence.join(", ")}`, "source");
  });
}

function renderRun(run, report) {
  const status = el("run-status");
  if (!run || !run.available) {
    status.textContent = "No recorded decision-room run is available.";
    return;
  }
  const { record, verification } = run;
  const agents = record.steps.filter((s) => !s.actor.startsWith("mcp:")).map((s) => s.actor);
  const engine = record.steps.filter((s) => s.actor.startsWith("mcp:")).map((s) => s.actor.replace("mcp:", "MCP "));
  status.textContent = `${record.status}. Run ${run.run_id}: ${engine.join(", ")} first, then the ${agents.join(", ")} agents, in the order listed. `
    + `Their full reports are kept verbatim in runs/${run.run_id}/reports/.`;
  const steps = el("run-steps");
  steps.replaceChildren();
  record.steps.forEach((step) => {
    const item = add(steps, "li");
    add(item, "strong", `${step.step}. ${step.actor.replace("mcp:", "MCP ")}`);
    add(item, "span", ` — ${step.purpose}`);
  });
  const facts = el("run-facts");
  facts.replaceChildren();
  const sameVerdict = record.deterministic_verdict.recommendation === report.decision.recommendation
    && record.deterministic_verdict.pilot_status === report.decision.pilot_status;
  const sameInputs = record.inputs.evidence_sha256 === report.meta.evidence_sha256
    && record.inputs.ledger_sha256 === report.meta.ledger_sha256;
  addFact(facts, "Verdict recorded by the run", badge(sameVerdict ? "pass" : "fail", "state", sameVerdict ? "Matches this dashboard" : "Differs — re-run the decision room"),
    record.deterministic_verdict.recommendation);
  addFact(facts, "Inputs", badge(sameInputs ? "pass" : "fail", "state", sameInputs ? "Same evidence and ledger" : "Different evidence or ledger"));
  addFact(facts, "Independent quote check", badge(verification.result === "PASS" ? "pass" : "fail", "state", verification.result),
    `${verification.line_cited_quotes_verified} of ${verification.line_cited_quotes_checked} line-cited quotes and ${verification.evidence_references_verified} of ${verification.evidence_references_checked} evidence references verified`);
  if (record.superseded_reports?.length) {
    addFact(facts, "Superseded reports", ...record.superseded_reports.map((s) => `${s.file}: ${s.reason}`));
  }
}

// ------------------------------------------------------------------ integrity, method, limitations

function renderIntegrity(report) {
  const { integrity } = report;
  const facts = el("integrity-facts");
  facts.replaceChildren();
  addFact(facts, "Citation integrity", badge(integrity.status === "PASS" ? "pass" : "fail", "state", integrity.status),
    `${integrity.citations_verified} of ${integrity.citations_checked} citations verified; ${integrity.failures.length} failures`);
  addFact(facts, "Rule", integrity.rule);
  addFact(facts, "Evidence pack fingerprint (SHA-256)", node("code", integrity.evidence_sha256, "hash"));
  addFact(facts, "Ledger fingerprint (SHA-256)", node("code", integrity.ledger_sha256, "hash"));
  addFact(facts, "Reproducibility", "The engine is deterministic: the same evidence and ledger always produce this exact report, independent of the run date.");
  const method = el("methodology");
  method.replaceChildren();
  report.methodology.forEach((step) => add(method, "li", step));
}

function renderLimitations(report) {
  const limits = el("limitation-list");
  limits.replaceChildren();
  report.limitations.forEach((l) => add(limits, "li", l));
  const questions = el("vendor-questions");
  questions.replaceChildren();
  report.vendor_questions.forEach((q) => add(questions, "li", q));
}

// ------------------------------------------------------------------ controls and start-up

function bindControls() {
  el("filters").addEventListener("submit", (event) => event.preventDefault());
  el("search").addEventListener("input", (event) => { state.query = event.target.value; renderClaims(); });
  el("status-filter").addEventListener("change", (event) => { state.status = event.target.value; renderClaims(); });
  el("severity-filter").addEventListener("change", (event) => { state.severity = event.target.value; renderClaims(); });
  const openTrails = () => document.querySelectorAll("details.evidence-trail").forEach((d) => { d.dataset.wasOpen = d.open; d.open = true; });
  const restoreTrails = () => document.querySelectorAll("details.evidence-trail").forEach((d) => { d.open = d.dataset.wasOpen === "true"; });
  window.addEventListener("beforeprint", openTrails);
  window.addEventListener("afterprint", restoreTrails);
  el("print-report").addEventListener("click", () => window.print());
  el("download-report").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(state.report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${state.report.meta.case_id}-evidence-report.json`;
    link.click();
    URL.revokeObjectURL(url);
  });
  el("print-report").disabled = false;
  el("download-report").disabled = false;
}

// A link such as #claim-C-04 opens that claim's evidence trail, so reviewers can share a direct link to the evidence.
function openLinkedClaim() {
  const match = /^#claim-(C-\d{2})$/.exec(window.location.hash);
  const card = match && document.getElementById(`claim-${match[1]}`);
  if (!card) return;
  card.querySelector("details.evidence-trail").open = true;
  card.scrollIntoView({ block: "start" });
}

async function fetchJson(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

async function init() {
  try {
    state.report = await fetchJson("/api/report");
    const report = state.report;
    renderDecision(report);
    renderNextActions(report);
    renderMetrics(report);
    renderStatusCounts(report);
    populateFilters(report.claims);
    renderClaims();
    renderMissing(report.missing_evidence);
    renderControls(report.policy_controls);
    renderConditions(report.decision);
    renderPerspectives(report.perspectives);
    renderIntegrity(report);
    renderLimitations(report);
    bindControls();
    el("load-status").textContent = "";
    el("load-status").hidden = true;
    document.body.dataset.ready = "true";
    window.addEventListener("hashchange", openLinkedClaim);
    openLinkedClaim();
  } catch (error) {
    el("recommendation").textContent = "Assessment unavailable";
    el("load-status").textContent = `The assessment could not be loaded (${error.message}). No recommendation is shown.`;
    return;
  }
  try {
    renderRun(await fetchJson("/api/run"), state.report);
  } catch (error) {
    el("run-status").textContent = `The recorded run could not be loaded (${error.message}).`;
  }
}

init();
