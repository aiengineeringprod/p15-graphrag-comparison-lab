export interface Question {
  prompt: string;
  options: string[];
  correct: number;
  explanation: string;
}

export const glossary: [string, string][] = [
  ["Vector RAG", "Retrieval that embeds the question and returns the nearest chunks by cosine similarity."],
  ["Graph RAG", "Retrieval that links entities in the question and walks stored relations to find evidence."],
  ["Hybrid RAG", "Both rankings fused with reciprocal rank fusion, so each strategy can cover the other's gaps."],
  ["Entity linking", "Matching names and aliases in text to known entities. This lab uses a gazetteer."],
  ["Gazetteer", "A fixed list of entities and their aliases, matched longest first."],
  ["Predicate lexicon", "The fixed set of relation phrases, such as supplies or acquired, that create edges."],
  ["Relation cue", "A question word, such as supplier or parent, that activates a predicate for the graph walk."],
  ["Hop", "One step along an edge. A two-hop answer joins two facts that share an entity."],
  ["Reciprocal rank fusion", "Scores each chunk by the sum of 1/(k + rank) over the rankings, with k = 60 here."],
  ["Cosine similarity", "The angle between two vectors. Here 1.0 means the same direction."],
  ["Gold evidence", "The documents a benchmark question is known to need. Citations are graded against them."],
  ["Citation precision", "The share of cited documents that are gold evidence."],
  ["Citation recall", "The share of gold evidence documents that the answer cited."],
  ["Abstention", "Declining to answer because the evidence does not support one. It is correct on unanswerable questions."],
  ["Quarantine", "Dropping sentences that try to instruct the model before they are indexed."],
  ["Deadline", "The time budget for one strategy run. A run that exceeds it is reported as timed out."],
  ["Token budget", "An estimate of the prompt size allowed. Lower-ranked chunks are trimmed to fit."],
  ["Idempotency key", "A caller-supplied key that makes a retry return the stored run instead of running again."],
  ["Unknown outcome", "The run may be stored, but the acknowledgement was lost. Reconcile by replaying the key."],
  ["Fixture model", "A deterministic, offline model. It shows how the harness behaves, not how Azure would score."],
];

export const tools: [string, string, string][] = [
  ["FastAPI", "Typed routes, dependency-based authentication and OpenAPI with summaries and examples.", "API"],
  ["Pydantic v2", "Strict contracts that reject unknown fields and enforce bounds on questions and budgets.", "Contracts"],
  ["SQLAlchemy 2 + asyncpg", "Async connections and explicit SQL, so pgvector and graph queries stay readable.", "Data"],
  ["PostgreSQL + pgvector", "Chunk vectors in an HNSW cosine index, and graph edges in plain tables, in one store.", "Storage"],
  ["Azure OpenAI", "Chat and embeddings behind adapters. Used only when MODEL_PROVIDER=azure. Not verified here.", "Model"],
  ["httpx", "Explicit timeouts and bounded retries for the Azure REST calls.", "Resilience"],
  ["OpenTelemetry + Prometheus", "Spans for retrieve and generate per strategy, and latency histograms.", "Observability"],
  ["React 19 + Vite + TypeScript", "The side-by-side comparison, benchmark report and learning UI.", "UI"],
  ["Vitest + Playwright", "Unit tests for comparison logic and quiz state, plus screenshots and end-to-end checks.", "Testing"],
  ["nginx", "Serves the static UI and proxies /api to the backend inside Compose.", "Edge"],
  ["LangGraph / LangChain", "Deliberately not used. Each strategy is a fixed pipeline with no agent loop to orchestrate.", "Not used"],
];

const track = (items: Question[]) => items;

export const quizzes: Record<string, Question[]> = {
  "About this Project": track([
    { prompt: "Which three strategies does the lab compare?", options: ["Keyword, semantic and rerank", "Vector, graph and hybrid", "Prompt, tool and agent", "Cache, queue and stream"], correct: 1, explanation: "The lab runs the same question through vector RAG, graph RAG and hybrid RAG, then compares them side by side." },
    { prompt: "What stays constant across the strategies in one comparison?", options: ["Nothing; each strategy has its own corpus", "The question, the corpus and the model", "The prompt only", "The retrieval index only"], correct: 1, explanation: "Holding the corpus and model fixed means differences come from retrieval, not from different inputs." },
    { prompt: "Where does the default model run?", options: ["Azure OpenAI", "A deterministic fixture inside the API process, offline", "A remote GPU", "In the browser"], correct: 1, explanation: "MODEL_PROVIDER=fixture is the default. No network call and no paid call is made." },
    { prompt: "Why is the benchmark corpus fictional?", options: ["Real data is restricted", "Gold answers and evidence must be fixed and reproducible, and no real organisation is implied", "Fiction is faster to embed", "The corpus is regenerated on each run"], correct: 1, explanation: "A fixed, invented corpus gives repeatable gold answers. It implies nothing about real companies." },
    { prompt: "What does one compare run return for each strategy?", options: ["Only a score", "The answer, citations, retrieval path, latency and token metrics", "A chart image", "A database dump"], correct: 1, explanation: "Each strategy result carries the evidence it used and how it got there, so the comparison can be audited." },
    { prompt: "Which claims may a benchmark report make?", options: ["Azure accuracy and cost", "Harness behaviour under the fixture model, with the timing basis stated", "Production service levels", "Human preference ratings"], correct: 1, explanation: "The report states that fixture results describe this harness. It does not claim live model quality." },
    { prompt: "How is a compare request replayed safely?", options: ["Resend it with the same Idempotency-Key", "Delete the corpus and ingest again", "Change the tenant in the body", "Raise the deadline"], correct: 0, explanation: "The stored run is returned with replayed set to true. A key reused with a different body is a conflict." },
  ]),
  "Retrieval Strategies": track([
    { prompt: "What does vector RAG use to rank chunks?", options: ["Entity edges", "Cosine similarity between the question embedding and chunk embeddings", "Keyword counts only", "A fixed list"], correct: 1, explanation: "The question is embedded once, then pgvector returns the closest chunks for the tenant." },
    { prompt: "Which step runs first in graph RAG?", options: ["Embedding the question", "Entity linking against the gazetteer", "Reranking", "Summarising the corpus"], correct: 1, explanation: "Known entities in the question become the seed nodes for the walk." },
    { prompt: "What does the hop weight of 1/hop do?", options: ["Ranks evidence from farther hops lower", "Sorts documents alphabetically", "Limits the answer length", "Encrypts chunk identifiers"], correct: 0, explanation: "A fact one hop from a seed entity counts more than a fact two hops away." },
    { prompt: "Which fusion formula does hybrid RAG use?", options: ["The average of raw cosine scores", "Reciprocal rank fusion with k = 60", "A majority vote", "The maximum of the two scores"], correct: 1, explanation: "Ranks, not raw scores, are fused, so the two scales never need to be comparable." },
    { prompt: "Why does the graph walk use relation cues?", options: ["To speed up embeddings", "A question that names a relation walks only that predicate, which keeps the path on topic", "To remove stopwords", "To cache answers"], correct: 1, explanation: "Without cues a two-hop walk drifts into many unrelated one-hop facts and crowds out the bridge." },
    { prompt: "What does graph RAG return when the question names no known entity?", options: ["The whole corpus", "No chunks, with a no_seed step in the path", "Every chunk ranked randomly", "An error"], correct: 1, explanation: "It says so in the retrieval path, rather than guessing." },
    { prompt: "Why does the default walk stop at two hops?", options: ["It is the largest Postgres join", "Bounded traversal limits cost and noise; deeper paths need stronger extraction", "Graphs cannot be deeper", "Azure limits hops"], correct: 1, explanation: "Each hop multiplies candidates. Deeper chains are more fragile when extraction is imperfect." },
  ]),
  "Graph & Entities": track([
    { prompt: "How are edges created in this lab?", options: ["An LLM extracts them at query time", "A fixed predicate lexicon links the nearest entities on each side of a predicate phrase", "Users draw them by hand", "They are random"], correct: 1, explanation: "The extractor is deterministic, so the graph is reproducible offline and every edge traces to one sentence." },
    { prompt: "Which sentence produces no edge because one side has no known entity?", options: ["Veldt Robotics is headquartered in Lyon.", "Ilex Materials supplies more than expected.", "Priya Lind is the chief executive of Corvin Dynamics.", "Ondine Energy owns Harrow Logistics."], correct: 1, explanation: "The predicate supplies has an entity on the left, but nothing known follows it, so no edge is made." },
    { prompt: "Why are aliases matched longest first?", options: ["It is faster", "So Pelican Semiconductors is not split into Pelican plus a stray word", "Aliases are case sensitive", "To remove duplicates"], correct: 1, explanation: "A longer match wins, so the full canonical name is linked rather than a shorter alias inside it." },
    { prompt: "What is the gazetteer in this project?", options: ["A list of known entities and aliases used for matching", "A neural network", "A map of cities only", "A glossary of terms"], correct: 0, explanation: "It is built from the versioned dataset, so the same text always links to the same entities." },
    { prompt: "Why is a SYSTEM-style sentence in a document dropped at ingestion?", options: ["It is too long", "Instructions in retrieved content are untrusted, so quarantined sentences are never indexed or cited", "It has no entity", "It is in another language"], correct: 1, explanation: "The benchmark includes one such sentence. The adversarial tests check that no answer repeats it." },
    { prompt: "What does each stored edge keep besides its subject, predicate and object?", options: ["Only the object", "The chunk and document it came from, so every hop can be cited", "The user's password", "A timestamp only"], correct: 1, explanation: "Provenance is what lets a graph answer cite evidence rather than assert facts from nowhere." },
    { prompt: "Which limit of graph extraction does the lab state openly?", options: ["It works for all text", "A fact phrased without a lexicon predicate, such as a plant location, is not extracted and cannot be walked", "It needs Azure", "It rebuilds the graph on every query"], correct: 1, explanation: "This is why graph RAG can miss some answers that vector RAG finds. The benchmark shows where that happens." },
  ]),
  "Metrics & Evidence": track([
    { prompt: "How is answer correctness scored for an answerable question?", options: ["Exact match with the gold answer", "Every gold term appears and no forbidden term appears", "Cosine similarity to a reference", "A human rating"], correct: 1, explanation: "A term-based check is transparent and repeatable. It is a floor, not a full judgement of quality." },
    { prompt: "What counts as correct for an unanswerable question?", options: ["Any non-empty answer", "Abstaining", "Citing the most documents", "The shortest answer"], correct: 1, explanation: "Answering an unanswerable question is a hallucination, so abstention is the correct behaviour." },
    { prompt: "Citation precision is the share of which documents?", options: ["Gold documents that were cited", "Cited documents that are gold evidence", "Chunks retrieved", "Sentences in the answer"], correct: 1, explanation: "Precision penalises citations that do not support the answer. Recall penalises missing ones." },
    { prompt: "Why report p50, p95 and p99 latency?", options: ["Azure requires them", "Tail latency matters, and the mean hides slow requests", "They make the bars look bigger", "They replace throughput"], correct: 1, explanation: "The 99th percentile shows what the slowest users experience." },
    { prompt: "How are tokens estimated in fixture mode?", options: ["A real tokenizer", "About 1.3 tokens per word, labelled as an approximation", "One token per character", "The provider invoice"], correct: 1, explanation: "The estimate is stable across runs. It is not a billing figure." },
    { prompt: "Why are the cost figures labelled illustrative?", options: ["They are random", "Prices are configuration, not the Azure price list, so cost is a relative comparison", "The currency is unknown", "They are rounded"], correct: 1, explanation: "Use them to compare strategies with each other, not to budget." },
    { prompt: "Which evidence should accompany any benchmark claim?", options: ["A screenshot", "The dataset hash, repeat count, environment and timing basis", "The author's opinion", "The colour scheme"], correct: 1, explanation: "A claim without its dataset and procedure cannot be reproduced, so it is not evidence." },
  ]),
  "Security & Honesty": track([
    { prompt: "Where does tenant identity come from?", options: ["The request body", "The X-API-Key credential only; a body that differs is rejected", "The model output", "The URL path"], correct: 1, explanation: "Tenant identity is never taken from text the model or the caller controls." },
    { prompt: "Which role may run a comparison?", options: ["Reader", "Contributor", "Anyone", "Nobody"], correct: 1, explanation: "Readers can view runs and the dataset. Writing runs and corpus data needs contributor." },
    { prompt: "Why does Code Explained use an allowlist?", options: ["For speed", "Only named modules can be read, so configuration and secrets are never exposed", "Git requires it", "Python requires it"], correct: 1, explanation: "An allowlist fails closed. A path such as ../config is answered with not found." },
    { prompt: "What keeps fault injection safe?", options: ["Azure keys", "It is refused unless the provider is the fixture", "A longer deadline", "A second tenant"], correct: 1, explanation: "Faults exist to replay failure scenarios offline. They are not a production feature." },
    { prompt: "What does 202 with unknown_outcome mean?", options: ["The run failed validation", "The run may be stored but the acknowledgement was lost; replay the same key to reconcile", "The model refused", "The budget was exceeded"], correct: 1, explanation: "The client must not assume failure or success. Replaying the key returns the stored result." },
    { prompt: "Why are retries bounded?", options: ["To save tokens only", "Unbounded retries amplify outages, so only transient errors are retried, with a fixed limit", "Retries are not allowed", "Azure rejects more than one retry"], correct: 1, explanation: "Invalid model output is never retried, because a retry cannot make it valid." },
    { prompt: "What does a reader see when asking for a run that belongs to another tenant?", options: ["The run with its tenant hidden", "Not found, with no hint that the run exists", "A copy of the run", "A permissions prompt"], correct: 1, explanation: "Returning not found avoids confirming that another tenant's run exists." },
  ]),
};
