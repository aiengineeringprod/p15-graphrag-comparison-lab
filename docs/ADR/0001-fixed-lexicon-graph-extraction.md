# ADR 0001: Deterministic entity and relation extraction for the graph strategy

Status: accepted for the learning lab.

## Context
Graph RAG needs edges that connect entities across documents. A production pipeline would ask an
LLM to extract them. That makes the benchmark non-reproducible offline and couples the graph
result to a model version.

## Decision
Entities come from a versioned gazetteer (names and aliases in `benchmark_v1.json`). Relations come
from a fixed predicate lexicon: the nearest known entity to the left and right of a predicate phrase
becomes the edge. Every edge stores the chunk and document it came from. A question that names a
relation (for example "supplier" or "parent") activates the matching predicates, so the two-hop walk
follows that relation only.

## Consequences
- Runs are reproducible offline, and every edge is citable.
- Facts phrased without a lexicon predicate are not extracted. The benchmark includes such cases
  implicitly (a plant location), so graph recall is limited by design.
- The lexicon and the benchmark were written together. Results therefore show how the harness
  behaves, not how graph retrieval performs on arbitrary text. Replacing the lexicon with an LLM
  extractor is the production step, and it needs its own evaluation.
