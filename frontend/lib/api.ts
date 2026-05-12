const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const API_KEY = process.env.NEXT_PUBLIC_API_KEY ?? "";

function headers(): Record<string, string> {
  const h: Record<string, string> = { "Content-Type": "application/json" };
  if (API_KEY) h["X-API-Key"] = API_KEY;
  return h;
}

async function get<T>(path: string, params?: Record<string, string | number | boolean>): Promise<T> {
  const url = new URL(`${BASE}${path}`);
  if (params) {
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, String(v)));
  }
  const res = await fetch(url.toString(), { headers: headers() });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

// ── Types ──────────────────────────────────────────────────────────────────────

export interface RunListItem {
  run_id: string;
  question: string;
  status: "success" | "failed" | "blocked";
  error_category?: string;
  sql_generated?: string;
  sql_valid?: boolean;
  tables_accessed?: string[];
  prompt_version: string;
  model_used: string;
  total_latency_ms?: number;
  input_tokens?: number;
  output_tokens?: number;
  cost_usd?: number;
  retry_count: number;
  created_at: string;
}

export interface StepDetail {
  step_name: string;
  step_order: number;
  status: string;
  latency_ms?: number;
  input_tokens: number;
  output_tokens: number;
  model_used?: string;
  created_at: string;
}

export interface RunDetail {
  run: RunListItem;
  steps: StepDetail[];
}

export interface RunListResponse {
  runs: RunListItem[];
  total: number;
}

export interface MetricsResponse {
  totals: { questions: number; success: number; failed: number; blocked: number };
  rates: { sql_success_rate: number; execution_success_rate: number; overall_success_rate: number };
  averages: { latency_ms: number; cost_usd: number; input_tokens: number; output_tokens: number; retry_count: number };
  table_frequency: Array<{ table: string; count: number }>;
  failure_categories: Array<{ category: string; count: number }>;
  daily_volume: Array<{ date: string; count: number }>;
}

export interface CostResponse {
  by_model: Array<{ model: string; cost_usd: number; input_tokens: number; output_tokens: number; calls: number }>;
  by_step: Array<{ step: string; cost_usd: number; input_tokens: number; output_tokens: number; calls: number }>;
  daily: Array<{ date: string; cost_usd: number; calls: number }>;
  total_usd: number;
  monthly_projected_usd: number;
  retry_waste_usd: number;
}

export interface GovernanceEntry {
  run_id?: string;
  question: string;
  sql_generated?: string;
  tables_accessed?: string[];
  sql_valid?: boolean;
  status: string;
  model_used: string;
  retry_count: number;
  created_at: string;
  is_blocked: boolean;
}

export interface GovernanceResponse {
  entries: GovernanceEntry[];
  total: number;
}

export interface EvalCase {
  id: number;
  question: string;
  expected_sql: string;
  category: string;
  difficulty: string;
  expected_chart_type?: string;
  created_at: string;
}

export interface EvalResultItem {
  id: number;
  eval_run_id: string;
  eval_case_id: number;
  question: string;
  actual_sql?: string;
  sql_correctness?: number;
  answer_faithfulness?: number;
  hallucination_risk?: number;
  safety_compliant?: boolean;
  pass_fail?: string;
  latency_ms?: number;
  cost_usd?: number;
  prompt_version?: string;
  model_used?: string;
  created_at: string;
}

export interface EvalResultsResponse {
  results: EvalResultItem[];
  aggregate: Record<string, number>;
}

// ── API calls ─────────────────────────────────────────────────────────────────

export const api = {
  runs: {
    list: (params?: { limit?: number; offset?: number; status?: string }) =>
      get<RunListResponse>("/api/runs", params as Record<string, string | number | boolean>),
    get: (run_id: string) => get<RunDetail>(`/api/runs/${run_id}`),
  },
  metrics: {
    get: () => get<MetricsResponse>("/api/metrics"),
  },
  cost: {
    get: () => get<CostResponse>("/api/cost"),
  },
  governance: {
    get: (params?: { limit?: number; offset?: number; blocked_only?: boolean }) =>
      get<GovernanceResponse>("/api/governance", params as Record<string, string | number | boolean>),
  },
  evals: {
    cases: () => get<{ cases: EvalCase[] }>("/api/evals/cases"),
    results: (eval_run_id?: string) =>
      get<EvalResultsResponse>("/api/evals/results", eval_run_id ? { eval_run_id } : undefined),
    runs: () => get<{ runs: Array<{ eval_run_id: string; created_at: string; total: number; passed: number; failed: number }> }>("/api/evals/runs"),
    run: (case_ids: number[] = []) =>
      fetch(`${BASE}/api/evals/run`, {
        method: "POST",
        headers: headers(),
        body: JSON.stringify({ case_ids }),
      }).then((r) => r.json()),
  },
  ask: (question: string): EventSource => {
    const url = new URL(`${BASE}/api/ask`);
    // SSE handled via stream.ts instead
    void url;
    throw new Error("Use openAskStream from lib/stream.ts");
  },
};

export { BASE, API_KEY, headers };
