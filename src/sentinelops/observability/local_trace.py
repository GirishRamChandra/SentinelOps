"""Optional local spans. No global provider, collector or network exporter."""

from contextlib import contextmanager


@contextmanager
def local_span(name: str, run_id: str):
    try:
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.sampling import ALWAYS_ON
        from opentelemetry.trace import (
            NonRecordingSpan,
            SpanContext,
            TraceFlags,
            set_span_in_context,
        )
    except ImportError:
        yield None
        return

    parent = NonRecordingSpan(
        SpanContext(
            trace_id=int(run_id, 16),
            span_id=1,
            is_remote=False,
            trace_flags=TraceFlags(TraceFlags.SAMPLED),
        )
    )
    provider = TracerProvider(resource=Resource({}), sampler=ALWAYS_ON)
    try:
        with provider.get_tracer("sentinelops.safety").start_as_current_span(
            name,
            context=set_span_in_context(parent),
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            yield f"{span.get_span_context().span_id:016x}"
    finally:
        provider.shutdown()
