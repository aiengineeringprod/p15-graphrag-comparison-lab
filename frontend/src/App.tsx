import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  BarChart3, BookOpen, Braces, ChevronRight, CircleHelp, Code2, ExternalLink, FileText,
  GitFork, Layers, LogOut, Network, ShieldCheck, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Benchmark from "./Benchmark";
import Compare from "./Compare";
import type { CompareRequestBody } from "./Compare";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import type { ApiOperation, BenchmarkReport, CompareResult, DatasetView, IngestResponse, Session } from "./types";

const KNOWLEDGE_PAGES: { label: string; icon: LucideIcon }[] = [
  { label: "About this Project", icon: FileText },
  { label: "From the Book", icon: BookOpen },
  { label: "Code Explained", icon: Code2 },
  { label: "Tools & Frameworks", icon: Layers },
  { label: "Term Glossary", icon: BookOpen },
  { label: "API Explorer", icon: Braces },
];
const WORKSPACE_PAGES = ["Compare Lab", "Benchmark Report"];
const WRITER_ROLES = ["contributor"];

const message = (failure: unknown, fallback: string) => (failure instanceof Error ? failure.message : fallback);

function usePrefersReducedMotion(): boolean {
  const query = "(prefers-reduced-motion: reduce)";
  const [reduced, setReduced] = useState(() => typeof window !== "undefined" && window.matchMedia(query).matches);
  useEffect(() => {
    const media = window.matchMedia(query);
    const update = () => setReduced(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return reduced;
}

export default function App() {
  const [page, setPage] = useState("Compare Lab");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dataset, setDataset] = useState<DatasetView | null>(null);
  const [compareResult, setCompareResult] = useState<CompareResult | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkReport | null>(null);
  const [corpusDocuments, setCorpusDocuments] = useState(0);
  const [module, setModule] = useState("compare");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);
  const reducedMotion = usePrefersReducedMotion();

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = response.status === 204 ? null : await response.json();
    if (!response.ok) throw new Error(`${data?.error?.code || response.status}: ${data?.error?.message || "Request failed"}`);
    return data as T;
  }, [key]);

  const connect = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const data = await response.json();
      if (!response.ok) throw new Error(`${data?.error?.code || response.status}: ${data?.error?.message || "Connection failed"}`);
      setKey(keyDraft);
      setSession(data as Session);
      setKeyDraft("");
    } catch (failure) {
      setError(message(failure, "Connection failed"));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!session) return;
    let disposed = false;
    const load = async () => {
      try {
        const [loaded, corpus] = await Promise.all([
          api<DatasetView>("/api/v1/dataset"),
          api<{ documents: unknown[] }>("/api/v1/corpus"),
        ]);
        if (!disposed) {
          setDataset(loaded);
          setCorpusDocuments(corpus.documents.length);
        }
      } catch (failure) {
        if (!disposed) setError(message(failure, "Could not load the benchmark dataset"));
      }
    };
    void load();
    return () => { disposed = true; };
  }, [api, session]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => {
      if (!disposed) setSource(result.source);
    }).catch((failure: unknown) => {
      if (!disposed) setSource(message(failure, "Source unavailable"));
    });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer" || operations.length > 0) return;
    fetch("/openapi.json").then((response) => response.json()).then((spec: {
      paths: Record<string, Record<string, { summary?: string }>>;
    }) => {
      setOperations(Object.entries(spec.paths).flatMap(([path, methods]) =>
        Object.entries(methods).map(([method, operation]) => ({ path, method, summary: operation.summary ?? "" }))));
    }).catch(() => setError("Could not load the OpenAPI document"));
  }, [operations.length, page]);

  const writer = session ? WRITER_ROLES.includes(session.role) : false;

  const runCompare = async (body: CompareRequestBody) => {
    if (!session) return { results: [] } as unknown as CompareResult;
    setBusy(true);
    setError("");
    try {
      const idempotencyKey = `ui-${crypto.randomUUID()}`;
      const result = await fetch("/api/v1/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-API-Key": key, "Idempotency-Key": idempotencyKey },
        body: JSON.stringify({ tenant_id: session.tenant_id, caller_id: session.caller_id,
          purpose: "Compare retrieval strategies from the lab UI", ...body }),
      });
      const data = await result.json();
      if (!result.ok && result.status !== 202) throw new Error(`${data?.error?.code || result.status}: ${data?.error?.message || "Compare failed"}`);
      setCompareResult(data as CompareResult);
      return data as CompareResult;
    } catch (failure) {
      setError(message(failure, "Compare failed"));
      throw failure;
    } finally {
      setBusy(false);
    }
  };

  const ingest = async () => {
    if (!session) return;
    setBusy(true);
    setError("");
    try {
      const outcome = await api<IngestResponse>("/api/v1/corpus/ingest", {
        method: "POST",
        body: JSON.stringify({ tenant_id: session.tenant_id, caller_id: session.caller_id,
          purpose: "Load the fixed benchmark corpus", dataset_version: dataset?.version ?? "benchmark-v1" }),
      });
      setCorpusDocuments(outcome.documents);
    } catch (failure) {
      setError(message(failure, "Ingestion failed"));
    } finally {
      setBusy(false);
    }
  };

  const runBenchmark = async (repeats: number) => {
    if (!session) return;
    setBusy(true);
    setError("");
    try {
      setBenchmark(await api<BenchmarkReport>("/api/v1/benchmarks", {
        method: "POST",
        body: JSON.stringify({ tenant_id: session.tenant_id, caller_id: session.caller_id,
          purpose: "Benchmark the three strategies", repeats }),
      }));
    } catch (failure) {
      setError(message(failure, "Benchmark failed"));
    } finally {
      setBusy(false);
    }
  };

  const nav = (label: string, Icon: LucideIcon, sub = false) => <button key={label}
    className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
    aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
    <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;
  const workspaceIcons: LucideIcon[] = [GitFork, BarChart3];

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><Network size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">15</span><div>GraphRAG Comparison<small>Volume 05 / Project 15</small></div><ChevronRight size={15} /></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {WORKSPACE_PAGES.map((label, index) => nav(label, workspaceIcons[index]))}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {KNOWLEDGE_PAGES.map(({ label, icon }) => nav(label, icon, true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding", CircleHelp)}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? `${session.tenant_id} / ${session.role}` : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
            setKey(""); setSession(null); setDataset(null); setCompareResult(null); setBenchmark(null); setCorpusDocuments(0);
          }}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P15</span><ChevronRight size={13} /><strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Fixture model · offline</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your learning workspace</strong><p>Use P15_API_KEY from your local .env. The key stays in memory and is cleared on refresh.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}

        {session && page === "Compare Lab" && <>
          <div className="notice">Corpus status: {corpusDocuments} document(s) loaded for {session.tenant_id}. Load the corpus once per tenant; re-loading identical content is a no-op.</div>
          <Compare dataset={dataset} writer={writer} reducedMotion={reducedMotion} onRun={runCompare}
            onIngest={ingest} busy={busy} result={compareResult} />
        </>}

        {session && page === "Benchmark Report" && <Benchmark report={benchmark} busy={busy} writer={writer} onRun={runBenchmark} />}

        {KNOWLEDGE_PAGES.some(({ label }) => label === page) && page !== "API Explorer" && <Knowledge page={page} module={module}
          setModule={setModule} source={source} reducedMotion={reducedMotion} />}

        {page === "API Explorer" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every operation below is loaded from the running backend's OpenAPI schema.</p></div>
            <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
          <div className="notice">Send X-API-Key on every protected route. Compare runs accept an optional Idempotency-Key header.</div>
          <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
            <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
          </article>)}</div>
          <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger</button>
          {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
          <div className="knowledge-grid api-examples"><article className="card"><h2>Compare one question</h2><pre>{JSON.stringify({
            tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-engineer",
            purpose: "Compare strategies on q05", question_id: "q05", strategies: ["vector", "graph", "hybrid"],
            top_k: 4, deadline_ms: 2000, fault: "none",
          }, null, 2)}</pre></article><article className="card"><h2>Actionable failure codes</h2>
            <p><b>401</b> AUTHENTICATION_REQUIRED</p><p><b>403</b> ROLE_REQUIRED / IDENTITY_MISMATCH</p>
            <p><b>404</b> QUESTION_NOT_FOUND / RUN_NOT_FOUND / MODULE_NOT_ALLOWED</p><p><b>409</b> CORPUS_NOT_INGESTED / IDEMPOTENCY_CONFLICT</p>
            <p><b>422</b> VALIDATION_FAILED / FAULT_INJECTION_DISABLED</p><p><b>202</b> unknown_outcome: reconcile by replaying the key</p>
            <p><b>503</b> DATABASE_UNAVAILABLE / DEPENDENCY_UNAVAILABLE</p></article></div>
        </section>}

        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        <footer><span>P15 / GraphRAG Comparison Lab</span><span>Fixture model by default. Not an Azure OpenAI benchmark. No production certification.</span></footer>
      </main>
    </div>
  </div>;
}
