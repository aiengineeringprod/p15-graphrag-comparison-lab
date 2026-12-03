export type Strategy = "vector" | "graph" | "hybrid";
export type RunStatus = "completed" | "timed_out" | "failed" | "unknown_outcome" | "mixed";
export type Fault = "none" | "slow_generation" | "transient_once" | "transient_always" | "persist_unknown";

export interface Session {
  tenant_id: string;
  caller_id: string;
  role: "reader" | "contributor";
}

export interface PathStep {
  step: string;
  detail: string;
}

export interface Citation {
  chunk_id: string;
  doc_id: string;
  score: number;
}

export interface StrategyMetrics {
  answer_correct: boolean | null;
  citation_precision: number | null;
  citation_recall: number | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  retrieval_calls: number;
  hops: number;
  attempts: number;
  budget_trimmed: boolean;
}

export interface StrategyResult {
  strategy: Strategy;
  status: "completed" | "timed_out" | "failed";
  error_code: string | null;
  answer: string;
  abstained: boolean;
  citations: Citation[];
  retrieval_path: PathStep[];
  latency_ms: number;
  metrics: StrategyMetrics | null;
}

export interface StageTiming {
  name: string;
  duration_ms: number;
}

export interface CompareResult {
  run_id: string;
  status: RunStatus;
  replayed: boolean;
  idempotency_key: string;
  tenant_id: string;
  question_id: string | null;
  question: string;
  answerable: boolean | null;
  dataset_version: string;
  fixture_model: string;
  stages: StageTiming[];
  results: StrategyResult[];
  trace_id: string;
  created_at: string;
}

export interface DatasetQuestion {
  question_id: string;
  text: string;
  category: string;
  answerable: boolean;
  gold_docs: string[];
}

export interface DatasetView {
  version: string;
  sha256: string;
  documents: number;
  entities: number;
  questions: DatasetQuestion[];
}

export interface IngestResponse {
  outcome: "created" | "updated" | "unchanged";
  dataset_version: string;
  documents: number;
  chunks: number;
  edges: number;
  quarantined_sentences: number;
  content_hash: string;
}

export interface StrategySummary {
  strategy: Strategy;
  samples: number;
  answer_correctness: number;
  citation_precision: number;
  citation_recall: number;
  abstention_accuracy: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  latency_p99_ms: number;
  mean_total_tokens: number;
  total_cost_usd: number;
}

export interface BenchmarkReport {
  run_id: string;
  status: "completed";
  dataset_version: string;
  dataset_sha256: string;
  questions: number;
  repeats: number;
  fixture_model: string;
  timing_basis: string;
  summaries: StrategySummary[];
  created_at: string;
}

export interface ApiOperation {
  path: string;
  method: string;
  summary: string;
}
