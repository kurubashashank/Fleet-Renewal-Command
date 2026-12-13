export type PageId =
  | 'overview'
  | 'agreements-approvals'
  | 'price-comparison'
  | 'timeline'
  | 'workspace';

export type DatasetId = string;

export interface DatasetInfo {
  id: DatasetId;
  label: string;
  path: string;
  question_count: number;
  task_count: number;
  document_count: number;
  mail_count: number;
  default_question_id: string | null;
  default_task_id: string | null;
  default_task_title: string | null;
  default_cutoff: string | null;
  evidence_kinds?: { id: string; label: string }[];
  files: { name: string; size_bytes: number }[];
}

export interface TaskItem {
  id: string;
  title: string;
  summary: string;
  room: string;
  org: string;
  owner_name: string | null;
  agreement_title: string;
  question_count: number;
  due: string;
}

export interface ScoredPayload {
  agreement: {
    source: string;
    riders: string[];
    lot: string;
    desk: string;
    cutoff: string;
    original: number;
    current: number;
  } | null;
  price: {
    quote: string;
    letter: string;
    annual: number;
    increase: number;
    bps: number;
    year_one: number;
  } | null;
  approval: {
    instruction: string | null;
    paused: boolean;
    policy: string;
    vp: string | null;
    finance: string | null;
    over_limit: boolean;
    cleared: boolean;
  } | null;
  followup: {
    owner: string;
    handoff: string | null;
    due: string;
    state: string;
    receipt: string | null;
  } | null;
  next: {
    action: string;
    reminder: string;
    ring: string | null;
    ledger: string | null;
  } | null;
}

export interface ResolvedMetadata {
  viewer_id: string;
  viewer_name: string;
  viewer_role: string;
  task_title: string;
  task_summary: string;
  agreement_title?: string;
  cutoff_display?: string;
  rider_details?: { id: string; title: string; series: string | null }[];
  quote_title?: string;
  quote_revision?: number | null;
  letter_subject?: string;
  letter_sender?: string | null;
  letter_at?: string | null;
  vp_name?: string | null;
  finance_name?: string | null;
  policy_max_bps?: number | null;
  policy_year_one_limit?: number | null;
  policy_note?: string | null;
  vp_decision?: string | null;
  finance_decision?: string | null;
  instruction_text?: string | null;
  instruction_at?: string | null;
  owner_name?: string | null;
  owner_label?: string | null;
  due_display?: string | null;
  handoff_status?: string | null;
  handoff_at?: string | null;
  receipt_sender_name?: string | null;
  receipt_to?: string | null;
  receipt_at?: string | null;
  receipt_first_line?: string | null;
  ring_display?: string | null;
  ledger_status?: string | null;
  ledger_owner_name?: string | null;
}

export interface QuestionSummary {
  id: string;
  org: string;
  viewer: string;
  viewer_name: string;
  viewer_role: string;
  owner_name: string | null;
  lot: string | null;
  agreement_label?: string | null;
  task: string;
  at: string;
  at_ist: string;
  at_display?: string;
  text: string;
  category: string;
  access_granted: boolean;
  scored: ScoredPayload;
  explanation?: string;
}

export interface VerificationCheck {
  label: string;
  passed: boolean;
  detail: string;
}

export interface CostComparison {
  original_annual: number;
  current_annual: number;
  standby_net_annual: number;
  quoted_fleet_annual: number;
  quoted_dispatch_annual: number;
  quoted_annual: number;
  annual_increase: number;
  increase_pct: number;
  increase_bps: number;
  mobilisation_once: number;
  year_one_total: number;
  policy_max_bps: number;
  policy_max_pct: number;
  policy_year_one_limit: number;
  over_limit: boolean;
  excluded_optional_gps_annual: number;
  excluded_deposit_once: number;
}

export interface QuoteComparisonRow {
  id: string;
  title: string;
  revision: number;
  lot: string | null;
  status: string;
  recorded_at: string;
  fleet_annual: number;
  dispatch_annual: number;
  annual_recurring: number;
  mobilisation_once: number;
  year_one: number;
  optional_gps_annual: number;
  deposit_once: number;
  eligible: boolean;
  selected: boolean;
  reason: string;
}

export interface AgreementDetails {
  base_id: string;
  base_title: string;
  base_status: string;
  recorded_at: string;
  effective_at: string;
  lot: string;
  supplier_sender: string;
  desk: string;
  cutoff: string;
  original_annual: number;
  current_annual: number;
  amendments: {
    id: string;
    title: string;
    series: string | null;
    status: string;
    recorded_at: string;
    effective_at: string;
    annual_delta: number;
    fitout_once: number;
    selected: boolean;
    reason: string;
  }[];
  other_agreements: {
    id: string;
    title: string;
    status: string;
    recorded_at: string;
    effective_at: string;
    reason: string;
  }[];
}

export interface ApprovalDetails {
  policy_id: string;
  policy_recorded_at: string | null;
  policy_note: string | null;
  vp_name: string;
  finance_name: string;
  max_bps: number;
  max_pct: number;
  year_one_limit: number;
  over_limit: boolean;
  cleared: boolean;
  paused: boolean;
  signoffs: {
    id: string;
    officer: string;
    quote_title: string;
    decision: string;
    at: string;
    is_active_quote: boolean;
    counted: boolean;
    reason: string;
  }[];
  chat_instructions: {
    id: string;
    writer: string;
    at: string;
    text: string;
    same_task: boolean;
    active_instruction: boolean;
    effect: string;
  }[];
}

export interface QuestionDetail {
  q: string;
  at: string;
  at_display?: string;
  room?: string;
  task?: string;
  access_granted: boolean;
  access_reason: string;
  scored: ScoredPayload;
  breakdown?: Record<string, string | number>;
  verification_checks?: VerificationCheck[];
  cost_comparison?: CostComparison;
  quote_comparison?: QuoteComparisonRow[];
  agreement_details?: AgreementDetails;
  approval_details?: ApprovalDetails;
  rejected_evidence: string[];
  summary: string;
  supplier_draft: { to: string; subject: string; body: string } | null;
  resolved?: ResolvedMetadata;
  question?: {
    id: string;
    org: string;
    viewer: string;
    task: string;
    at: string;
    text: string;
  };
}

export interface CheckerResult {
  passed: boolean;
  exit_code: number;
  score: number | null;
  max_score: number;
  summary: string;
  groups_breakdown: string;
  score_line: string;
  failed_cases: string[];
  raw_output: string;
  stderr: string;
}

export interface RunSummary {
  run_id: string;
  run_name?: string;
  dataset_id: DatasetId;
  status: 'running' | 'completed' | 'failed' | 'cancelled';
  total_questions: number;
  processed_questions: number;
  progress_pct: number;
  output_file: string;
  output_filename: string;
  checker: CheckerResult | null;
  started_at: string;
  completed_at: string | null;
  elapsed_seconds: number | null;
  error: string | null;
}

export interface TimelineEvent {
  id: string;
  table: string;
  at: string;
  raw_at: string;
  actor?: string | null;
  title: string;
  detail: string;
  record: Record<string, unknown>;
}

export interface TimelineResponse {
  dataset_id: string;
  task_id: string;
  room: string;
  org: string;
  snapshot_at: string | null;
  snapshots: {
    id: string;
    at: string;
    raw_at: string;
    viewer: string;
    viewer_name?: string | null;
    owner_name?: string | null;
    text: string;
    scored: ScoredPayload;
  }[];
  events: TimelineEvent[];
}

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info';
  title: string;
  message: string;
}

export interface AssistantReply {
  question_id: string;
  at: string;
  viewer_name: string | null;
  owner_name: string | null;
  bus_booked: boolean;
  state: string;
  answer: string;
  key_points: string[];
  next_step: string;
  citations: string[];
  verification_checks?: VerificationCheck[];
  reminder_proposal?: ScoredPayload['next'];
  supplier_draft: { to: string; subject: string; body: string } | null;
}

export type SimulationScenario =
  | 'deliver_hold_email'
  | 'accept_handoff'
  | 'proposed_handoff'
  | 'vp_pause_contact'
  | 'internal_done_chat'
  | 'draft_or_wrong_desk'
  | 'future_record_hidden'
  | 'duplicate_replay';

export interface SimulationStateView {
  owner_name: string | null;
  reservation_state: string;
  booked: boolean;
  receipt_id: string | null;
  paused: boolean;
  cleared: boolean;
  action: string;
  reminder: string;
  ring_display: string | null;
  ledger: string | null;
}

export interface SimulationResponse {
  dataset_id: string;
  question_id: string;
  scenario: SimulationScenario;
  snapshot_at: string;
  injected_summary: string;
  recompute_ms: number;
  idempotent_replay_verified: boolean;
  rejected_notes?: string[];
  before: SimulationStateView;
  after: SimulationStateView;
  changes: { field: string; before: string; after: string }[];
}
