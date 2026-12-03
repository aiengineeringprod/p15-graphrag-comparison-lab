import { useState } from "react";
import type { FormEvent } from "react";
import { CheckCircle2, GitFork, Play, Sparkles, XCircle } from "lucide-react";
import { STRATEGY_LABEL, STRATEGY_ORDER, answerVerdict, barPercent, bestBy, formatMs, formatPercent, formatStatus, formatUsd, maxOf, orderedResults } from "./logic";
import type { CompareResult, DatasetView, Fault, Strategy, StrategyResult } from "./types";

export interface CompareRequestBody {
  question_id?: string;
  question?: string;
  strategies: Strategy[];
  deadline_ms: number;
  fault: Fault;
  top_k: number;
}

const FAULTS: [Fault, string][] = [
  ["none", "No fault"],
  ["transient_once", "Transient error once (retry succeeds)"],
  ["transient_always", "Transient error always (retries exhausted)"],
  ["slow_generation", "Slow model (deadline exceeded)"],
  ["persist_unknown", "Lost acknowledgement (unknown outcome)"],
];

/** One strategy column. Path steps appear one after another; the CSS honours reduced motion. */
export function StrategyColumn({ item, index, maxLatency, maxTokens, winners }: {
  item: StrategyResult; index: number; maxLatency: number; maxTokens: number;
  winners: Partial<Record<Strategy, string[]>>;
}) {
  const metrics = item.metrics;
  const badges = winners[item.strategy] ?? [];
  return <article className={`card strategy-column column-${item.strategy} ${item.status}`} aria-label={`${STRATEGY_LABEL[item.strategy]} result`}>
    <div className="card-heading"><div><span className="eyebrow">STRATEGY {index + 1}</span><h2>{STRATEGY_LABEL[item.strategy]}</h2></div>
      <span className={`status status-${item.status === "completed" ? "completed" : item.status}`}><span />{formatStatus(item.status)}</span></div>
    <div className="badge-row">{badges.map((badge) => <span className="winner-badge" key={badge}>{badge}</span>)}</div>
    <h3 className="column-subhead">Retrieval path</h3>
    <ol className="path-list" aria-label={`${STRATEGY_LABEL[item.strategy]} retrieval path`}>
      {item.retrieval_path.map((step, stepIndex) => <li className="path-step" key={`${step.step}-${stepIndex}`}
        style={{ animationDelay: `${stepIndex * 0.22}s` }}>
        <strong>{formatStatus(step.step)}</strong><span>{step.detail}</span></li>)}
    </ol>
    <h3 className="column-subhead">Answer</h3>
    <p className="answer-text" data-testid="answer">{item.answer || (item.error_code ? `No answer: ${item.error_code}` : "")}</p>
    <div className="verdict-row"><span className={`verdict verdict-${answerVerdict(item).replaceAll(" ", "-")}`}>
      {answerVerdict(item) === "correct" ? <CheckCircle2 size={15} /> : answerVerdict(item) === "incorrect" ? <XCircle size={15} /> : <Sparkles size={15} />}
      {answerVerdict(item)}</span>{item.abstained && item.status === "completed" && <span className="tag">abstained</span>}</div>
    <h3 className="column-subhead">Citations</h3>
    <div className="citation-row">{item.citations.length === 0 && <span className="muted">none</span>}
      {item.citations.map((citation) => <span className="citation-chip" key={citation.chunk_id}>{citation.chunk_id}</span>)}</div>
    <div className="metric-bars">
      <Metric label="Latency" value={formatMs(item.latency_ms)} percent={barPercent(item.latency_ms, maxLatency)} />
      <Metric label="Tokens" value={metrics ? `${metrics.total_tokens}` : "n/a"} percent={metrics ? barPercent(metrics.total_tokens, maxTokens) : 0} />
      <Metric label="Citation precision" value={formatPercent(metrics?.citation_precision)} percent={(metrics?.citation_precision ?? 0) * 100} />
      <Metric label="Citation recall" value={formatPercent(metrics?.citation_recall)} percent={(metrics?.citation_recall ?? 0) * 100} />
    </div>
    <p className="muted small-print">{metrics ? `${formatUsd(metrics.cost_usd)} est. · ${metrics.retrieval_calls} retrieval call(s) · ${metrics.hops} hop(s) · ${metrics.attempts} attempt(s)` : "No metrics: the run did not complete."}</p>
  </article>;
}

function Metric({ label, value, percent }: { label: string; value: string; percent: number }) {
  return <div className="metric-bar"><div className="metric-label"><span>{label}</span><strong>{value}</strong></div>
    <span className="bar-track" aria-hidden="true"><span className="bar-fill" style={{ width: `${Math.min(100, percent)}%` }} /></span></div>;
}

export function winnersFor(results: StrategyResult[]): Partial<Record<Strategy, string[]>> {
  const map: Partial<Record<Strategy, string[]>> = {};
  const add = (strategy: Strategy | null, label: string) => {
    if (strategy) map[strategy] = [...(map[strategy] ?? []), label];
  };
  add(bestBy(results, (item) => item.latency_ms, "min"), "fastest");
  add(bestBy(results, (item) => item.metrics?.total_tokens ?? null, "min"), "fewest tokens");
  add(bestBy(results, (item) => item.metrics?.citation_precision ?? null, "max"), "most precise citations");
  return map;
}

export default function Compare({ dataset, writer, reducedMotion, onRun, onIngest, busy, result }: {
  dataset: DatasetView | null;
  writer: boolean;
  reducedMotion: boolean;
  onRun: (body: CompareRequestBody) => Promise<CompareResult>;
  onIngest: () => Promise<void>;
  busy: boolean;
  result: CompareResult | null;
}) {
  const [mode, setMode] = useState<"benchmark" | "free">("benchmark");
  const [questionId, setQuestionId] = useState("q05");
  const [freeText, setFreeText] = useState("Which company acquired the supplier of Veldt Robotics?");
  const [selected, setSelected] = useState<Strategy[]>([...STRATEGY_ORDER]);
  const [fault, setFault] = useState<Fault>("none");
  const [deadline, setDeadline] = useState(2000);
  const [topK, setTopK] = useState(4);
  const [localError, setLocalError] = useState("");

  const toggle = (strategy: Strategy) => setSelected((current) =>
    current.includes(strategy) ? current.filter((item) => item !== strategy) : [...current, strategy].sort(
      (a, b) => STRATEGY_ORDER.indexOf(a) - STRATEGY_ORDER.indexOf(b)));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setLocalError("");
    if (selected.length === 0) { setLocalError("Select at least one strategy."); return; }
    const body: CompareRequestBody = {
      strategies: selected, deadline_ms: deadline, fault, top_k: topK,
      ...(mode === "benchmark" ? { question_id: questionId } : { question: freeText }),
    };
    try {
      await onRun(body);
    } catch {
      // The parent page shows the failure in its error banner.
    }
  };

  const columns = result ? orderedResults(result) : [];
  const maxLatency = maxOf(columns.map((item) => item.latency_ms));
  const maxTokens = maxOf(columns.flatMap((item) => (item.metrics ? [item.metrics.total_tokens] : [])));
  const winners = winnersFor(columns);
  const selectedQuestion = dataset?.questions.find((question) => question.question_id === questionId);

  return <section className="fade-in">
    <div className="page-title"><div><span className="eyebrow">PROJECT 15 / COMPARE</span><h1>Same question. Three retrievers.</h1>
      <p>Choose a benchmark question or write your own, then watch each strategy walk its path. Citations, latency and token cost appear side by side.</p></div>
      <span className="chapter-tag"><GitFork size={14} /> vector · graph · hybrid</span></div>

    <form className="card compare-controls" onSubmit={(event) => { void submit(event); }}>
      <div className="control-grid">
        <fieldset className="control">
          <legend>Question</legend>
          <div className="tabs" role="tablist" aria-label="Question source">
            <button type="button" className={mode === "benchmark" ? "selected" : ""} onClick={() => setMode("benchmark")}>Benchmark question</button>
            <button type="button" className={mode === "free" ? "selected" : ""} onClick={() => setMode("free")}>Free text</button>
          </div>
          {mode === "benchmark" ? <>
            <label htmlFor="question-select">Benchmark question</label>
            <select id="question-select" value={questionId} onChange={(event) => setQuestionId(event.target.value)} disabled={!dataset}>
              {(dataset?.questions ?? []).map((question) => <option key={question.question_id} value={question.question_id}>
                {question.question_id} · {question.category.replace("_", " ")} · {question.text}</option>)}
            </select>
            {selectedQuestion && <small>{selectedQuestion.answerable ? `Gold evidence: ${selectedQuestion.gold_docs.join(", ")}` : "Unanswerable: the correct behaviour is to abstain."}</small>}
          </> : <>
            <label htmlFor="free-question">Your question (no gold answer, so no accuracy score)</label>
            <input id="free-question" value={freeText} maxLength={500} onChange={(event) => setFreeText(event.target.value)} />
          </>}
        </fieldset>
        <fieldset className="control">
          <legend>Strategies</legend>
          {STRATEGY_ORDER.map((strategy) => <label className="check" key={strategy}>
            <input type="checkbox" checked={selected.includes(strategy)} onChange={() => toggle(strategy)} /> {STRATEGY_LABEL[strategy]}</label>)}
          <label htmlFor="top-k">Top-k chunks</label>
          <input id="top-k" type="number" min={1} max={8} value={topK} onChange={(event) => setTopK(Number(event.target.value))} />
        </fieldset>
        <fieldset className="control">
          <legend>Budgets and faults</legend>
          <label htmlFor="deadline">Deadline (ms)</label>
          <input id="deadline" type="number" min={100} max={10000} step={50} value={deadline} onChange={(event) => setDeadline(Number(event.target.value))} />
          <label htmlFor="fault">Replayable fault (fixture only)</label>
          <select id="fault" value={fault} onChange={(event) => setFault(event.target.value as Fault)}>
            {FAULTS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </fieldset>
      </div>
      {localError && <div className="notice" role="alert">{localError}</div>}
      <div className="action-row">
        <button className="primary" disabled={busy || !dataset || selected.length === 0}><Play size={15} /> {busy ? "Running..." : "Run comparison"}</button>
        <button type="button" className="secondary" disabled={busy || !writer} onClick={() => { void onIngest(); }}>Load benchmark corpus</button>
        {!writer && <span className="muted">Readers can view runs. Use a contributor key to run comparisons.</span>}
      </div>
    </form>

    {result && <div className="compare-summary card">
      <div><span className="eyebrow">RUN {result.run_id.slice(0, 8)}</span><h2>{result.question}</h2>
        <p className="muted">Status {formatStatus(result.status)} · {result.replayed ? "replayed from stored run" : "new run"} · model {result.fixture_model} · dataset {result.dataset_version}</p></div>
      <div className="stage-list">{result.stages.map((stage) => <span className="tag" key={stage.name}>{formatStatus(stage.name)} {formatMs(stage.duration_ms)}</span>)}</div>
    </div>}

    <div className={`compare-grid ${reducedMotion ? "no-motion" : ""}`} aria-live="polite">
      {columns.length === 0 && <div className="card empty-state"><Sparkles className="teal" /><p>Run a comparison to see three retrieval paths side by side.</p></div>}
      {columns.map((item, index) => <StrategyColumn key={item.strategy} item={item} index={index}
        maxLatency={maxLatency} maxTokens={maxTokens} winners={winners} />)}
    </div>
  </section>;
}
