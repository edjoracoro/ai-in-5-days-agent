"""OpenTelemetry distributed tracing setup for multi-agent and tool spans."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Optional

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

_TRACER_INITIALIZED = False


def init_tracing(
    service_name: str = "synthetix-ops-agent",
    enable_console_export: bool = False,
) -> trace.Tracer:
    """Initialize OpenTelemetry TracerProvider once and return a Tracer."""
    global _TRACER_INITIALIZED
    if not _TRACER_INITIALIZED:
        provider = TracerProvider(
            resource=Resource.create({"service.name": service_name})
        )
        if enable_console_export:
            provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)
        _TRACER_INITIALIZED = True
    return trace.get_tracer(service_name)


def get_tracer(service_name: str = "synthetix-ops-agent") -> trace.Tracer:
    """Return the configured OpenTelemetry tracer."""
    return init_tracing(service_name=service_name)


@contextmanager
def trace_span(
    name: str,
    attributes: Optional[dict[str, str | int | float | bool]] = None,
) -> Iterator[trace.Span]:
    """Context manager creating a child OpenTelemetry span with safe attributes."""
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, value)
        yield span
