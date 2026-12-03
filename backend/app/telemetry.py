"""OpenTelemetry spans and Prometheus metrics. Spans export only when OTLP is configured."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

SERVICE = "p15-graphrag-comparison-lab"
tracer = trace.get_tracer(SERVICE, "1.0.0")
compare_runs = Counter("p15_compare_runs", "Compare runs by terminal status", ["status"])
strategy_outcomes = Counter("p15_strategy_outcomes", "Per-strategy outcome", ["strategy", "status"])
strategy_seconds = Histogram(
    "p15_strategy_seconds",
    "Wall-clock time of one strategy run (retrieval plus generation)",
    ["strategy"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10),
)


def configure_tracing() -> TracerProvider:
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE}))
    trace.set_tracer_provider(provider)
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
        )
    return provider
