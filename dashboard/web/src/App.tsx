import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  GitPullRequest,
  Pause,
  Play,
  RefreshCw,
  Server,
  ShieldAlert,
  Sliders,
  Sparkles,
  Terminal,
  X,
} from "lucide-react";
import SetupWizard from "./components/SetupWizard";
import type {
  Incident,
  IncidentStatus,
  LifecycleEvent,
  OverviewResponse,
  ProjectRegistration,
} from "./types";

const COLUMNS: { key: string; label: string; statuses: IncidentStatus[] }[] = [
  { key: "detected", label: "Detected", statuses: ["detected"] },
  { key: "triaged", label: "Triaged (Story)", statuses: ["triaged"] },
  { key: "engineering", label: "Engineering & Tests", statuses: ["engineering", "verifying"] },
  { key: "pr_open", label: "PR / MR Open", statuses: ["pr_open", "deployed"] },
  { key: "verified", label: "Verified & Closed", statuses: ["verified"] },
  { key: "needs_human", label: "Needs Human", statuses: ["needs_human"] },
];

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

function renderColoredDiff(diff: string) {
  return diff.split("\n").map((line, i) => {
    let cls = "";
    if (line.startsWith("+") && !line.startsWith("+++")) cls = "diff-add";
    else if (line.startsWith("-") && !line.startsWith("---")) cls = "diff-del";
    else if (line.startsWith("@@")) cls = "diff-hunk";
    return (
      <div key={i} className={cls}>
        {line || " "}
      </div>
    );
  });
}

export default function App() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [events, setEvents] = useState<LifecycleEvent[]>([]);
  const [projects, setProjects] = useState<ProjectRegistration[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<"board" | "stream" | "fleet">("board");
  const [sseConnected, setSseConnected] = useState(false);
  const [scenario, setScenario] = useState("zero_division");
  const [injecting, setInjecting] = useState(false);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [showWizardBanner, setShowWizardBanner] = useState(false);

  const fetchAll = useCallback(async () => {
    try {
      const [ovRes, incRes, evRes, prRes, cfgRes] = await Promise.all([
        fetch("/api/overview"),
        fetch("/api/incidents"),
        fetch("/api/events?limit=80"),
        fetch("/api/projects"),
        fetch("/api/config"),
      ]);
      if (ovRes.ok) setOverview(await ovRes.json());
      if (incRes.ok) setIncidents(await incRes.json());
      if (evRes.ok) setEvents(await evRes.json());
      if (prRes.ok) setProjects(await prRes.json());
      if (cfgRes.ok) {
        const cfg = await cfgRes.json();
        setShowWizardBanner(!cfg.wizard_completed);
      }
    } catch {
      // Backend may be starting up
    }
  }, []);

  useEffect(() => {
    fetchAll();
    const es = new EventSource("/api/stream");
    es.addEventListener("connected", () => setSseConnected(true));
    es.addEventListener("lifecycle", (msg) => {
      try {
        const parsed: LifecycleEvent = JSON.parse(msg.data);
        setEvents((prev) => [parsed, ...prev].slice(0, 120));
      } catch {
        // ignore
      }
      fetchAll();
    });
    es.onerror = () => setSseConnected(false);
    const poll = setInterval(fetchAll, 5000);
    return () => {
      es.close();
      clearInterval(poll);
    };
  }, [fetchAll]);

  const selectedIncident = incidents.find((i) => i.id === selectedId) ?? null;
  const globalPaused = overview?.budget.global_paused ?? false;

  const handleTogglePause = async () => {
    await fetch(globalPaused ? "/api/control/resume" : "/api/control/pause", { method: "POST" });
    await fetchAll();
  };

  const handleInjectDemo = async () => {
    setInjecting(true);
    try {
      await fetch("/api/demo/inject", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario, project_id: "orders-api" }),
      });
      await fetchAll();
    } finally {
      setTimeout(() => setInjecting(false), 600);
    }
  };

  const handleIncidentAction = async (id: string, action: "remediate" | "verify" | "dismiss") => {
    await fetch(`/api/incidents/${id}/${action}`, { method: "POST" });
    await fetchAll();
  };

  const handleProjectUpdate = async (
    projectId: string,
    patch: Partial<Pick<ProjectRegistration, "autonomy_level" | "paused" | "engineer_llm">>
  ) => {
    await fetch(`/api/projects/${projectId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    await fetchAll();
  };

  const tokenPct = overview
    ? Math.min(100, (overview.budget.tokens_used / Math.max(1, overview.budget.daily_token_budget)) * 100)
    : 0;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <Bot size={20} />
          </div>
          <div>
            <h1>Software Factory — Mission Control</h1>
            <p>Autonomous Multi-Cloud &amp; Multi-LLM Software Lifecycle</p>
          </div>
        </div>

        <div className="controls">
          <span className={`pill ${sseConnected ? "live" : ""}`}>
            <span className="dot" />
            {sseConnected ? "Live Stream" : "Reconnecting"}
          </span>

          <select value={scenario} onChange={(e) => setScenario(e.target.value)} aria-label="Demo scenario">
            <option value="zero_division">Demo Bug: ZeroDivisionError (Empty Cart)</option>
            <option value="currency_keyerror">Demo Bug: KeyError (Lowercase Currency)</option>
          </select>

          <button className="primary" onClick={handleInjectDemo} disabled={injecting || globalPaused}>
            <Sparkles size={14} />
            {injecting ? "Triggering..." : "Run Autonomous Loop"}
          </button>

          <button className={globalPaused ? "success" : "danger"} onClick={handleTogglePause}>
            {globalPaused ? <Play size={14} /> : <Pause size={14} />}
            {globalPaused ? "Resume Factory" : "Pause Kill Switch"}
          </button>

          <button onClick={() => setWizardOpen(true)} title="Open Optional Visual Setup Wizard">
            <Sliders size={14} /> Setup Wizard
          </button>

          <button onClick={fetchAll} title="Refresh">
            <RefreshCw size={14} />
          </button>
        </div>
      </header>

      <main className="main-container">
        {showWizardBanner && (
          <div className="wizard-banner">
            <div>
              <strong>Optional Visual Setup Available:</strong> Configure AWS/Azure, ADO/GitLab,
              Claude/Codex/Foundry/Bedrock/Local LLMs, and export <code>terraform.tfvars</code>{" "}
              without editing config files.
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="primary" onClick={() => setWizardOpen(true)}>
                <Sliders size={13} /> Launch Setup Wizard
              </button>
              <button onClick={() => setShowWizardBanner(false)}>Dismiss</button>
            </div>
          </div>
        )}
        <section className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">
              Active Incidents <Activity size={14} />
            </div>
            <div className="kpi-value">{overview?.kpis.active_incidents ?? 0}</div>
            <div className="kpi-sub">{overview?.kpis.managed_projects ?? 0} managed services</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">
              Autonomous PRs Open <GitPullRequest size={14} />
            </div>
            <div className="kpi-value" style={{ color: "var(--accent)" }}>
              {overview?.kpis.prs_open ?? 0}
            </div>
            <div className="kpi-sub">Linked to ADO / GitLab stories</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">
              Verified Fixes <CheckCircle2 size={14} />
            </div>
            <div className="kpi-value" style={{ color: "var(--green)" }}>
              {overview?.kpis.verified_fixes ?? 0}
            </div>
            <div className="kpi-sub">Avg MTTR: {overview?.kpis.avg_mttr_seconds ?? 0}s</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">
              Needs Human <ShieldAlert size={14} />
            </div>
            <div
              className="kpi-value"
              style={{ color: (overview?.kpis.needs_human ?? 0) > 0 ? "var(--red)" : "var(--text)" }}
            >
              {overview?.kpis.needs_human ?? 0}
            </div>
            <div className="kpi-sub">Guardrail / retry escalations</div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">
              Daily LLM Budget <Cpu size={14} />
            </div>
            <div className="kpi-value" style={{ fontSize: 20 }}>
              ${(overview?.budget.cost_usd ?? 0).toFixed(4)}
              <span style={{ fontSize: 12, color: "var(--muted)", fontWeight: 400 }}>
                {" "}
                / ${(overview?.budget.daily_cost_cap_usd ?? 25).toFixed(0)}
              </span>
            </div>
            <div className="kpi-sub">
              {(overview?.budget.tokens_used ?? 0).toLocaleString()} /{" "}
              {(overview?.budget.daily_token_budget ?? 500000).toLocaleString()} tokens
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${tokenPct}%` }} />
            </div>
          </div>
        </section>

        <nav className="tabs">
          <button className={`tab-btn ${tab === "board" ? "active" : ""}`} onClick={() => setTab("board")}>
            <Activity size={14} /> Lifecycle Board
          </button>
          <button className={`tab-btn ${tab === "stream" ? "active" : ""}`} onClick={() => setTab("stream")}>
            <Terminal size={14} /> Live Agent Stream ({events.length})
          </button>
          <button className={`tab-btn ${tab === "fleet" ? "active" : ""}`} onClick={() => setTab("fleet")}>
            <Server size={14} /> Managed Fleet &amp; Providers ({projects.length})
          </button>
        </nav>

        {tab === "board" && (
          <section className="kanban">
            {COLUMNS.map((col) => {
              const items = incidents.filter((inc) => col.statuses.includes(inc.status));
              return (
                <div key={col.key} className="column">
                  <div className="column-header">
                    <span>{col.label}</span>
                    <span className="count-badge">{items.length}</span>
                  </div>
                  <div className="column-body">
                    {items.length === 0 ? (
                      <div className="empty-col">No incidents in stage</div>
                    ) : (
                      items.map((inc) => (
                        <div key={inc.id} className="card" onClick={() => setSelectedId(inc.id)}>
                          <div className="card-top">
                            <span className={`sev sev-${inc.severity}`}>{inc.severity}</span>
                            <span className="card-id">{inc.id}</span>
                          </div>
                          <div className="card-title">{inc.title}</div>
                          <div className="card-meta">
                            <span className="tag">{inc.service_name}</span>
                            {inc.work_item && <span className="tag">{inc.work_item.id}</span>}
                            {inc.pull_request && <span className="tag">{inc.pull_request.id}</span>}
                            {inc.occurrence_count > 1 && <span className="tag">x{inc.occurrence_count}</span>}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              );
            })}
          </section>
        )}

        {tab === "stream" && (
          <section className="stream-box">
            {events.length === 0 ? (
              <div className="empty-col">
                No agent activity yet. Click <strong>Run Autonomous Loop</strong> above to watch a live run.
              </div>
            ) : (
              events.map((ev) => (
                <div key={ev.id} className="stream-row">
                  <span className="mono" style={{ color: "var(--muted)" }}>
                    {formatTime(ev.timestamp)}
                  </span>
                  <span className={`agent-badge ${ev.agent}`}>{ev.agent}</span>
                  <span className="mono" style={{ color: "var(--accent)" }}>
                    {ev.event_type}
                  </span>
                  <span>{ev.message}</span>
                </div>
              ))
            )}
          </section>
        )}

        {tab === "fleet" && (
          <section className="fleet-grid">
            {projects.map((p) => (
              <div key={p.id} className="fleet-card">
                <div className="fleet-row">
                  <strong>{p.name}</strong>
                  <span className={`pill ${p.paused ? "paused" : "live"}`}>
                    <span className="dot" />
                    {p.paused ? "Paused" : "Monitoring"}
                  </span>
                </div>
                <div className="card-meta">
                  <span className="tag">cloud:{p.cloud_provider}</span>
                  <span className="tag">scm:{p.platform}</span>
                  <span className="tag">triage:{p.triage_llm}</span>
                  <span className="tag">engineer:{p.engineer_llm}</span>
                </div>
                <div className="fleet-row">
                  <label style={{ color: "var(--muted)" }}>Autonomy Policy</label>
                  <select
                    value={p.autonomy_level}
                    onChange={(e) => handleProjectUpdate(p.id, { autonomy_level: e.target.value })}
                  >
                    <option value="L1_ADVISORY">L1 — Advisory Only</option>
                    <option value="L2_PR_GATED">L2 — PR Gated (Default)</option>
                    <option value="L3_AUTONOMOUS_CANARY">L3 — Autonomous Canary</option>
                  </select>
                </div>
                <div className="fleet-row">
                  <label style={{ color: "var(--muted)" }}>Engineer LLM</label>
                  <select
                    value={p.engineer_llm}
                    onChange={(e) => handleProjectUpdate(p.id, { engineer_llm: e.target.value })}
                  >
                    <option value="mock">Mock (Local Demo)</option>
                    <option value="claude">Anthropic Claude</option>
                    <option value="codex">OpenAI Codex</option>
                    <option value="foundry">Azure AI Foundry</option>
                    <option value="bedrock">AWS Bedrock</option>
                    <option value="local">Local LLM (Ollama/vLLM)</option>
                  </select>
                </div>
                <div className="fleet-row">
                  <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>
                    {p.repo_url || p.repo_path}
                  </span>
                  <button
                    className={p.paused ? "success" : "danger"}
                    onClick={() => handleProjectUpdate(p.id, { paused: !p.paused })}
                  >
                    {p.paused ? "Resume" : "Pause"}
                  </button>
                </div>
              </div>
            ))}
          </section>
        )}
      </main>

      {selectedIncident && (
        <div className="drawer-backdrop" onClick={() => setSelectedId(null)}>
          <aside className="drawer" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
              <div>
                <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 6 }}>
                  <span className={`sev sev-${selectedIncident.severity}`}>{selectedIncident.severity}</span>
                  <span className="mono" style={{ color: "var(--muted)" }}>
                    {selectedIncident.id}
                  </span>
                  <span className="tag">{selectedIncident.status}</span>
                </div>
                <h2 style={{ margin: 0, fontSize: 18 }}>{selectedIncident.title}</h2>
              </div>
              <button onClick={() => setSelectedId(null)}>
                <X size={16} />
              </button>
            </div>

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="primary"
                onClick={() => handleIncidentAction(selectedIncident.id, "remediate")}
                disabled={selectedIncident.status === "verified"}
              >
                <Sparkles size={14} /> Run / Retry Engineer Agent
              </button>
              <button
                className="success"
                onClick={() => handleIncidentAction(selectedIncident.id, "verify")}
                disabled={selectedIncident.status === "verified"}
              >
                <CheckCircle2 size={14} /> Verify Deploy &amp; Close Story
              </button>
              <button
                className="danger"
                onClick={() => handleIncidentAction(selectedIncident.id, "dismiss")}
              >
                Dismiss
              </button>
            </div>

            {selectedIncident.escalation_reason && (
              <div className="drawer-section" style={{ borderColor: "var(--red)" }}>
                <h3 style={{ color: "var(--red)", display: "flex", alignItems: "center", gap: 6 }}>
                  <AlertTriangle size={14} /> Escalation Notice
                </h3>
                <div>{selectedIncident.escalation_reason}</div>
              </div>
            )}

            <div className="drawer-section">
              <h3>Triage &amp; Work Item</h3>
              <p style={{ marginTop: 0, fontSize: 13 }}>{selectedIncident.summary}</p>
              {selectedIncident.triage && (
                <p style={{ fontSize: 13, color: "var(--muted)" }}>
                  <strong>Root Cause Hypothesis:</strong> {selectedIncident.triage.root_cause_hypothesis}
                </p>
              )}
              <div className="card-meta">
                <span className="tag">fp:{selectedIncident.fingerprint}</span>
                {selectedIncident.work_item && (
                  <span className="tag">
                    {selectedIncident.work_item.platform}:{selectedIncident.work_item.id}
                  </span>
                )}
                {selectedIncident.llm_provider && (
                  <span className="tag">
                    llm:{selectedIncident.llm_provider}/{selectedIncident.llm_model}
                  </span>
                )}
                <span className="tag">{selectedIncident.tokens_used} tokens</span>
              </div>
            </div>

            <div className="drawer-section">
              <h3>Scrubbed Telemetry Evidence (PII &amp; Prompt-Injection Guarded)</h3>
              <pre className="code-block mono">{selectedIncident.scrubbed_evidence}</pre>
            </div>

            {selectedIncident.plan && (
              <div className="drawer-section">
                <h3>Autonomous Engineering Plan</h3>
                <ol style={{ margin: 0, paddingLeft: 20, fontSize: 13, lineHeight: 1.6 }}>
                  {selectedIncident.plan.plan_steps.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ol>
              </div>
            )}

            {selectedIncident.attempts.length > 0 && (
              <div className="drawer-section">
                <h3>Automated Test Verification ({selectedIncident.attempts.length} attempt(s))</h3>
                {selectedIncident.attempts.map((a) => (
                  <div key={a.attempt} style={{ marginBottom: 10 }}>
                    <div style={{ fontSize: 12, marginBottom: 4 }}>
                      <strong>Attempt #{a.attempt}</strong> —{" "}
                      <span style={{ color: a.success ? "var(--green)" : "var(--red)" }}>
                        {a.success ? "PASSED" : "FAILED"}
                      </span>{" "}
                      <span className="mono" style={{ color: "var(--muted)" }}>
                        ({a.test_command})
                      </span>
                    </div>
                    <pre className="code-block mono">{a.test_output}</pre>
                  </div>
                ))}
              </div>
            )}

            {selectedIncident.pull_request && (
              <div className="drawer-section">
                <h3>
                  Autonomous PR / MR — {selectedIncident.pull_request.id} (
                  {selectedIncident.pull_request.source_branch})
                </h3>
                <div className="card-meta" style={{ marginBottom: 10 }}>
                  <span className="tag">branch:{selectedIncident.pull_request.source_branch}</span>
                  <span className="tag">target:{selectedIncident.pull_request.target_branch}</span>
                  {selectedIncident.pull_request.commit_sha && (
                    <span className="tag">commit:{selectedIncident.pull_request.commit_sha}</span>
                  )}
                  <span className="tag">status:{selectedIncident.pull_request.status}</span>
                </div>
                {selectedIncident.pull_request.diff && (
                  <pre className="code-block mono">
                    {renderColoredDiff(selectedIncident.pull_request.diff)}
                  </pre>
                )}
              </div>
            )}
          </aside>
        </div>
      )}

      <SetupWizard open={wizardOpen} onClose={() => setWizardOpen(false)} onSaved={fetchAll} />
    </div>
  );
}
