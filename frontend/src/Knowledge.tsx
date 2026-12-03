import { ArrowRight, BookOpen, CheckCircle2, Code2, GitFork, Layers, ShieldCheck } from "lucide-react";
import { glossary, tools } from "./knowledge-data";

export const CODE_TABS: [string, string][] = [
  ["compare", "Comparison run: strategies, deadlines, retries, idempotency"],
  ["corpus", "Ingestion and tenant-scoped pgvector and graph reads"],
  ["graph_extract", "Entity linking and relation extraction"],
  ["vector_rag", "Strategy 1: vector retrieval"],
  ["graph_rag", "Strategy 2: graph walk with relation cues"],
  ["hybrid_rag", "Strategy 3: reciprocal rank fusion"],
  ["answer_correctness", "Metric: answer correctness"],
  ["citation_precision", "Metric: citation precision"],
  ["citation_recall", "Metric: citation recall"],
  ["latency", "Metric: latency percentiles"],
  ["llm", "Fixture and Azure generation adapters"],
  ["main", "HTTP routes, roles and error envelope"],
];

/** Inline SVG: three lanes from one question. The dot travels each lane; static under reduced motion. */
export function StrategyInfographic({ reducedMotion }: { reducedMotion: boolean }) {
  const lanes = [
    { y: 40, label: "Vector", steps: ["embed question", "cosine top-k", "cite chunks"] },
    { y: 110, label: "Graph", steps: ["link entities", "walk 2 hops", "cite edge chunks"] },
    { y: 180, label: "Hybrid", steps: ["vector + graph", "fuse by RRF", "top-k chunks"] },
  ];
  return <figure className="infographic" aria-label="Three retrieval lanes from the same question">
    <svg viewBox="0 0 900 230" role="img" aria-labelledby="strategy-title">
      <title id="strategy-title">Vector, graph and hybrid retrieval lanes</title>
      <rect x={10} y={10} width={130} height={210} rx={12} className="chunk-box" />
      <text x={75} y={108} textAnchor="middle" className="infographic-caption">Same question</text>
      {lanes.map((lane, laneIndex) => <g key={lane.label}>
        <text x={160} y={lane.y + 5} className="infographic-caption">{lane.label}</text>
        {lane.steps.map((step, index) => {
          const x = 220 + index * 230;
          return <g key={step} className="infographic-node" style={{ animationDelay: `${laneIndex * 0.2 + index * 0.12}s` }}>
            <rect x={x} y={lane.y - 22} width={190} height={44} rx={10} />
            <text x={x + 95} y={lane.y + 5} textAnchor="middle">{step}</text>
          </g>;
        })}
        <path id={`lane-${laneIndex}`} d={`M 150 ${lane.y} L 830 ${lane.y}`} className="infographic-link" fill="none" />
        {!reducedMotion && <circle r={6} className="infographic-dot"><animateMotion dur={`${4 + laneIndex}s`} repeatCount="indefinite" path={`M 150 ${lane.y} L 830 ${lane.y}`} /></circle>}
      </g>)}
    </svg>
  </figure>;
}

/** Inline SVG: a two-hop path. Pelican supplies Veldt, and Corvin acquired Pelican. */
export function TwoHopInfographic() {
  return <figure className="infographic" aria-label="Two-hop path: Corvin acquired Pelican, and Pelican supplies Veldt">
    <svg viewBox="0 0 900 170" role="img" aria-labelledby="hop-title">
      <title id="hop-title">Two-hop evidence path</title>
      {[["Veldt Robotics", 90], ["Pelican Semiconductors", 400], ["Corvin Dynamics", 720]].map(([label, x]) =>
        <g key={String(label)}><circle cx={Number(x)} cy={75} r={44} className="graph-node" />
          <text x={Number(x)} y={80} textAnchor="middle" className="graph-label">{String(label)}</text></g>)}
      <line x1={136} y1={75} x2={354} y2={75} className="graph-edge" markerEnd="url(#arrow)" />
      <text x={245} y={62} textAnchor="middle" className="infographic-caption">SUPPLIES (hop 1)</text>
      <line x1={446} y1={75} x2={674} y2={75} className="graph-edge" markerEnd="url(#arrow)" />
      <text x={560} y={62} textAnchor="middle" className="infographic-caption">ACQUIRED (hop 2)</text>
      <defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
        <path d="M0,0 L8,4 L0,8 z" className="graph-arrow" /></marker></defs>
      <text x={450} y={150} textAnchor="middle" className="infographic-caption">
        Vector search on the question alone can miss the second fact, because it never names Veldt.</text>
    </svg>
  </figure>;
}

export function Architecture() {
  return <div className="architecture" aria-label="Ingest, retrieve three ways, generate, measure">
    {[["01", "Ingest", "Chunk, quarantine, embed, extract edges"], ["02", "Retrieve", "Vector, graph or hybrid"],
      ["03", "Generate", "Extractive fixture or Azure chat"], ["04", "Measure", "Correctness, citations, latency, tokens"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 3 && <ArrowRight className="flow-arrow" size={18} />}
      </div>)}
  </div>;
}

export default function Knowledge({ page, module, setModule, source, reducedMotion }: {
  page: string; module: string; setModule: (module: string) => void; source: string; reducedMotion: boolean;
}) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P15</span>
      <h1>{page}</h1><p>Three ways to retrieve evidence, the metrics that judge them, and what the fixture can and cannot show.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">THEME / GRAPHRAG</span>
        <h2>Same question, three retrievers.<br />Compare the evidence, not just the answer.</h2>
        <p>Vector RAG finds similar text. Graph RAG follows stated relations between entities. Hybrid RAG fuses both rankings. Every run reports the citations, path, latency and token cost for each.</p></div>
        <GitFork size={100} strokeWidth={1} /></article>
      <StrategyInfographic reducedMotion={reducedMotion} />
      <div className="knowledge-grid">
        <article className="card"><BookOpen className="teal" /><h2>Why compare on one dataset</h2>
          <p>Holding the corpus, questions and model fixed means a difference in answers comes from retrieval. The benchmark has 13 questions across single-hop, multi-hop, unanswerable and adversarial cases.</p></article>
        <article className="card"><Layers className="teal" /><h2>Where graphs help</h2>
          <p>A question that joins two facts through a shared entity can fail for vector search, which may never surface the bridging fact. The two-hop walk follows that bridge explicitly.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>Untrusted content</h2>
          <p>A sentence that tries to instruct the model is quarantined at ingestion. It is never indexed, cited or used as evidence.</p></article>
        <article className="card"><CheckCircle2 className="teal" /><h2>Honest limits</h2>
          <p>The default model is extractive and deterministic. Its numbers describe this harness, not Azure OpenAI. Graph extraction is lexicon-based and misses facts phrased without a known predicate.</p></article>
      </div>
      <TwoHopInfographic />
      <Architecture />
    </>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
      <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
        <h2>{name}</h2><p>{description}</p></article>)}</div>}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend modules, read from the API. Configuration and secrets are never exposed.</p></div></div>
      <div className="tabs" role="tablist">{CODE_TABS.map(([name]) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
      <div className="code-caption">{CODE_TABS.find(([name]) => name === module)?.[1]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
  </section>;
}
