import type { CompareResult, Strategy, StrategyResult } from "./types";

export const STRATEGY_ORDER: Strategy[] = ["vector", "graph", "hybrid"];

export const STRATEGY_LABEL: Record<Strategy, string> = {
  vector: "Vector RAG",
  graph: "Graph RAG",
  hybrid: "Hybrid RAG",
};

export const formatStatus = (status: string) => status.replaceAll("_", " ");

export const formatMs = (value: number) => (value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value.toFixed(1)} ms`);

export const formatUsd = (value: number) => `$${value.toFixed(6)}`;

export const formatPercent = (value: number | null | undefined) =>
  value === null || value === undefined ? "n/a" : `${Math.round(value * 100)}%`;

/** Bar width as a share of the largest value, with a minimum so small values stay visible. */
export function barPercent(value: number, max: number): number {
  if (max <= 0) return 0;
  return Math.max(4, Math.min(100, (value / max) * 100));
}

/** Results in the fixed strategy order, so the three columns line up across runs. */
export function orderedResults(result: CompareResult): StrategyResult[] {
  const byName = new Map(result.results.map((item) => [item.strategy, item]));
  return STRATEGY_ORDER.flatMap((name) => {
    const found = byName.get(name);
    return found ? [found] : [];
  });
}

/** The strategy with the best value for a metric, among completed results only. */
export function bestBy(
  results: StrategyResult[],
  pick: (result: StrategyResult) => number | null,
  direction: "min" | "max",
): Strategy | null {
  const candidates = results
    .filter((item) => item.status === "completed")
    .map((item) => ({ strategy: item.strategy, value: pick(item) }))
    .filter((item): item is { strategy: Strategy; value: number } => item.value !== null);
  if (candidates.length === 0) return null;
  const sorted = [...candidates].sort((a, b) => (direction === "min" ? a.value - b.value : b.value - a.value));
  return sorted[0].strategy;
}

/** Highest value in a list, guarded against an empty list. */
export function maxOf(values: number[]): number {
  return values.length === 0 ? 0 : Math.max(...values);
}

export function answerVerdict(item: StrategyResult): string {
  if (item.status !== "completed") return formatStatus(item.error_code ?? item.status);
  if (item.metrics?.answer_correct === null) return "free-text question";
  return item.metrics?.answer_correct ? "correct" : "incorrect";
}
