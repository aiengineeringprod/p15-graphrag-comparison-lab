// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { StrategyColumn, winnersFor } from "./Compare";
import type { StrategyResult } from "./types";

afterEach(cleanup);

const graph: StrategyResult = {
  strategy: "graph", status: "completed", error_code: null, answer: "Corvin Dynamics acquired Pelican.",
  abstained: false, citations: [{ chunk_id: "pelican-deals#p1", doc_id: "pelican-deals", score: 1 }],
  retrieval_path: [
    { step: "entity_linking", detail: "matched: Veldt Robotics" },
    { step: "hop_1", detail: "Pelican Semiconductors -SUPPLIES-> Veldt Robotics" },
  ],
  latency_ms: 2.5,
  metrics: {
    answer_correct: true, citation_precision: 1, citation_recall: 0.5, prompt_tokens: 90, completion_tokens: 10,
    total_tokens: 100, cost_usd: 0.00002, retrieval_calls: 2, hops: 2, attempts: 1, budget_trimmed: false,
  },
};

test("renders each retrieval step, the citation and the verdict for one strategy", () => {
  render(<StrategyColumn item={graph} index={1} maxLatency={5} maxTokens={200} winners={{ graph: ["fastest"] }} />);
  const path = screen.getByRole("list", { name: "Graph RAG retrieval path" });
  expect(within(path).getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByText("pelican-deals#p1")).toBeTruthy();
  expect(screen.getByText("correct")).toBeTruthy();
  expect(screen.getByText("fastest")).toBeTruthy();
});

test("a failed strategy shows its error code and no metrics", () => {
  const failed: StrategyResult = { ...graph, status: "timed_out", error_code: "DEPENDENCY_TIMEOUT", answer: "", metrics: null, citations: [] };
  render(<StrategyColumn item={failed} index={1} maxLatency={5} maxTokens={0} winners={{}} />);
  expect(screen.getByText("No answer: DEPENDENCY_TIMEOUT")).toBeTruthy();
  expect(screen.getByText("No metrics: the run did not complete.")).toBeTruthy();
});

test("winner labels go to the right strategies", () => {
  const vector: StrategyResult = { ...graph, strategy: "vector", latency_ms: 1, metrics: { ...graph.metrics!, total_tokens: 300, citation_precision: 0.5 } };
  const winners = winnersFor([graph, vector]);
  expect(winners.graph).toContain("most precise citations");
  expect(winners.graph).toContain("fewest tokens");
  expect(winners.vector).toEqual(["fastest"]);
});
