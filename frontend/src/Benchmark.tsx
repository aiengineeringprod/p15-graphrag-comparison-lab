import { BarChart3, Play } from "lucide-react";
import { STRATEGY_LABEL, barPercent, formatMs, formatPercent, formatUsd, maxOf } from "./logic";
import type { BenchmarkReport, StrategySummary } from "./types";

const METRICS: { key: keyof StrategySummary; label: string; kind: "percent" | "ms" | "number" | "usd" }[] = [
  { key: "answer_correctness", label: "Answer correctness", kind: "percent" },
  { key: "citation_precision", label: "Citation precision", kind: "percent" },
  { key: "citation_recall", label: "Citation recall", kind: "percent" },
  { key: "abstention_accuracy", label: "Abstention accuracy", kind: "percent" },
  { key: "latency_p50_ms", label: "Latency p50", kind: "ms" },
  { key: "latency_p95_ms", label: "Latency p95", kind: "ms" },
  { key: "latency_p99_ms", label: "Latency p99", kind: "ms" },
  { key: "mean_total_tokens", label: "Mean tokens per question", kind: "number" },
  { key: "total_cost_usd", label: "Total est. cost", kind: "usd" },
];

const display = (value: number, kind: "percent" | "ms" | "number" | "usd") => {
  if (kind === "percent") return formatPercent(value);
  if (kind === "ms") return formatMs(value);
  if (kind === "usd") return formatUsd(value);
  return value.toFixed(1);
};

/** Each metric is a row with one bar per strategy. Bars grow from zero on mount; reduced motion disables it. */
export default function Benchmark({ report, busy, writer, onRun }: {
  report: BenchmarkReport | null;
  busy: boolean;
  writer: boolean;
  onRun: (repeats: number) => Promise<void>;
}) {
  return <section className="fade-in">
    <div className="page-title"><div><span className="eyebrow">PROJECT 15 / EVALUATION</span><h1>Benchmark report</h1>
      <p>Every question runs through every strategy, repeated for latency percentiles. Fixture results describe this harness only.</p></div>
      <span className="chapter-tag"><BarChart3 size={14} /> fixed dataset</span></div>

    <div className="card action-row">
      <button className="primary" disabled={busy || !writer} onClick={() => { void onRun(3); }}><Play size={15} /> {busy ? "Running benchmark..." : "Run benchmark (3 repeats)"}</button>
      {!writer && <span className="muted">Readers can view stored reports. Use a contributor key to run the benchmark.</span>}
    </div>

    {report ? <>
      <div className="notice">{report.timing_basis} Model: {report.fixture_model}. Dataset {report.dataset_version} (sha256 {report.dataset_sha256.slice(0, 12)}…), {report.questions} questions, {report.repeats} repeats.</div>
      <div className="card benchmark-table">
        <table>
          <thead><tr><th>Metric</th>{report.summaries.map((item) => <th key={item.strategy}>{STRATEGY_LABEL[item.strategy]}</th>)}</tr></thead>
          <tbody>{METRICS.map((metric) => {
            const values = report.summaries.map((item) => Number(item[metric.key]));
            const max = maxOf(values);
            return <tr key={metric.key}>
              <th scope="row">{metric.label}</th>
              {report.summaries.map((item) => {
                const value = Number(item[metric.key]);
                return <td key={item.strategy}>
                  <div className="bench-cell"><strong>{display(value, metric.kind)}</strong>
                    <span className="bar-track" aria-hidden="true"><span className="bar-fill grow" style={{ width: `${barPercent(value, max)}%` }} /></span></div>
                </td>;
              })}
            </tr>;
          })}</tbody>
        </table>
      </div>
      <p className="muted small-print">Samples per strategy: {report.summaries[0]?.samples ?? 0}. Abstention is scored on every question, so unanswerable questions count there.</p>
    </> : <div className="card empty-state"><BarChart3 className="teal" /><p>No benchmark report yet. Load the corpus, then run the benchmark.</p></div>}
  </section>;
}
