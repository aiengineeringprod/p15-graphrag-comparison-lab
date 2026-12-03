import { describe, expect, test } from "vitest";
import { barPercent, bestBy, formatMs, formatPercent, formatUsd, maxOf, orderedResults } from "./logic";
import type { CompareResult, StrategyResult } from "./types";

const metrics = (overrides: Partial<NonNullable<StrategyResult["metrics"]>> = {}) => ({
  answer_correct: true, citation_precision: 1, citation_recall: 1, prompt_tokens: 100, completion_tokens: 20,
  total_tokens: 120, cost_usd: 0.00003, retrieval_calls: 1, hops: 0, attempts: 1, budget_trimmed: false,
  ...overrides,
});

const result = (strategy: StrategyResult["strategy"], overrides: Partial<StrategyResult> = {}): StrategyResult => ({
  strategy, status: "completed", error_code: null, answer: "", abstained: false, citations: [],
  retrieval_path: [], latency_ms: 2, metrics: metrics(), ...overrides,
});

describe("formatting", () => {
  test("formats milliseconds, dollars and percentages", () => {
    expect(formatMs(12.34)).toBe("12.3 ms");
    expect(formatMs(2500)).toBe("2.50 s");
    expect(formatUsd(0.0000312)).toBe("$0.000031");
    expect(formatPercent(0.666)).toBe("67%");
    expect(formatPercent(null)).toBe("n/a");
  });
});

describe("bar and ordering helpers", () => {
  test("bars keep a visible minimum and never exceed 100", () => {
    expect(barPercent(0.001, 100)).toBe(4);
    expect(barPercent(200, 100)).toBe(100);
    expect(barPercent(5, 0)).toBe(0);
  });

  test("results are always presented in vector, graph, hybrid order", () => {
    const compare = { results: [result("hybrid"), result("vector"), result("graph")] } as CompareResult;
    expect(orderedResults(compare).map((item) => item.strategy)).toEqual(["vector", "graph", "hybrid"]);
  });

  test("maxOf handles empty input", () => {
    expect(maxOf([])).toBe(0);
    expect(maxOf([3, 9, 4])).toBe(9);
  });
});

describe("best-strategy selection", () => {
  test("picks the lowest latency among completed results only", () => {
    const results = [
      result("vector", { latency_ms: 5 }),
      result("graph", { latency_ms: 1, status: "timed_out", metrics: null }),
      result("hybrid", { latency_ms: 3 }),
    ];
    // graph is fastest overall, but it timed out, so hybrid (3 ms) is the best completed result
    expect(bestBy(results, (item) => item.latency_ms, "min")).toBe("hybrid");
  });

  test("picks the highest citation precision and returns null when nothing completed", () => {
    const results = [
      result("vector", { metrics: metrics({ citation_precision: 0.5 }) }),
      result("hybrid", { metrics: metrics({ citation_precision: 1 }) }),
    ];
    expect(bestBy(results, (item) => item.metrics?.citation_precision ?? null, "max")).toBe("hybrid");
    expect(bestBy([result("graph", { status: "failed", metrics: null })], () => 1, "min")).toBeNull();
  });
});
