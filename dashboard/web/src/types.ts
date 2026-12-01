export type IncidentStatus =
  | "detected"
  | "triaged"
  | "engineering"
  | "verifying"
  | "pr_open"
  | "deployed"
  | "verified"
  | "needs_human"
  | "dismissed";

export interface TriageAnalysis {
  title: string;
  severity: "P0" | "P1" | "P2" | "P3";
  summary: string;
  root_cause_hypothesis: string;
  suspected_files: string[];
  acceptance_criteria: string[];
  confidence: number;
  actionable: boolean;
}

export interface WorkItem {
  id: string;
  platform: string;
  title: string;
  description: string;
  url: string;
  status: string;
  labels: string[];
}

export interface RemediationPlan {
  summary: string;
  root_cause: string;
  plan_steps: string[];
  test_command: string;
  rollback_notes: string;
  risk_level: string;
}

export interface PullRequest {
  id: string;
  platform: string;
  title: string;
  description: string;
  source_branch: string;
  target_branch: string;
  url: string;
  status: string;
  diff: string;
  commit_sha: string;
}

export interface PatchRunAttempt {
  attempt: number;
  success: boolean;
  test_command: string;
  test_output: string;
  files_changed: string[];
  lines_changed: number;
  tokens_used: number;
  cost_usd: number;
  error: string;
  timestamp: string;
}

export interface Incident {
  id: string;
  fingerprint: string;
  project_id: string;
  service_name: string;
  environment: string;
  status: IncidentStatus;
  severity: "P0" | "P1" | "P2" | "P3";
  title: string;
  summary: string;
  scrubbed_evidence: string;
  occurrence_count: number;
  first_seen: string;
  last_seen: string;
  resolved_at: string | null;
  triage: TriageAnalysis | null;
  work_item: WorkItem | null;
  plan: RemediationPlan | null;
  pull_request: PullRequest | null;
  attempts: PatchRunAttempt[];
  tokens_used: number;
  cost_usd: number;
  llm_provider: string;
  llm_model: string;
  escalation_reason: string;
  updated_at: string;
}

export interface LifecycleEvent {
  id: string;
  timestamp: string;
  project_id: string;
  incident_id: string;
  agent: string;
  event_type: string;
  level: string;
  message: string;
  payload: Record<string, unknown>;
}

export interface ProjectRegistration {
  id: string;
  name: string;
  repo_path: string;
  repo_url: string;
  cloud_provider: string;
  platform: string;
  triage_llm: string;
  engineer_llm: string;
  autonomy_level: string;
  paused: boolean;
  test_command: string;
  last_heartbeat: string;
}

export interface OverviewResponse {
  kpis: {
    active_incidents: number;
    prs_open: number;
    verified_fixes: number;
    needs_human: number;
    managed_projects: number;
    avg_mttr_seconds: number;
  };
  stage_counts: Record<string, number>;
  budget: {
    date: string;
    tokens_used: number;
    daily_token_budget: number;
    cost_usd: number;
    daily_cost_cap_usd: number;
    global_paused: boolean;
  };
}

export interface WizardConfigState {
  wizard_completed: boolean;
  environment: string;
  cloud_provider: "local" | "aws" | "azure";
  autonomy_level: "L1_ADVISORY" | "L2_PR_GATED" | "L3_AUTONOMOUS_CANARY";
  default_project_id: string;
  default_project_name: string;
  default_repo_path: string;
  default_test_command: string;
  llm: {
    triage_provider: "mock" | "claude" | "codex" | "foundry" | "bedrock" | "local";
    engineer_provider: "mock" | "claude" | "codex" | "foundry" | "bedrock" | "local";
    anthropic_api_key: string;
    claude_triage_model: string;
    claude_engineer_model: string;
    openai_api_key: string;
    codex_triage_model: string;
    codex_engineer_model: string;
    foundry_endpoint: string;
    foundry_api_key: string;
    foundry_api_version: string;
    foundry_triage_deployment: string;
    foundry_engineer_deployment: string;
    bedrock_region: string;
    bedrock_triage_model: string;
    bedrock_engineer_model: string;
    local_base_url: string;
    local_api_key: string;
    local_triage_model: string;
    local_engineer_model: string;
  };
  platform: {
    platform: "local" | "ado" | "gitlab";
    ado_org_url: string;
    ado_project: string;
    ado_repo_id: string;
    ado_pat: string;
    ado_work_item_type: string;
    gitlab_url: string;
    gitlab_project_id: string;
    gitlab_token: string;
    default_branch: string;
  };
  guardrails: {
    max_retries: number;
    cooldown_minutes: number;
    max_files_changed: number;
    max_lines_changed: number;
    daily_token_budget: number;
    per_incident_token_budget: number;
    daily_cost_cap_usd: number;
    forbidden_paths: string[];
    allowed_branch_prefixes: string[];
  };
}
