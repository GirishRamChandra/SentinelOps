import pytest
from pydantic import TypeAdapter, ValidationError

from sentinelops.orchestration.state import Alert, InvestigationState
from sentinelops.tools.contracts import DiagnosticRequest, LogSearch, RecoveryAction

WINDOW = {"start": "2026-01-01T00:00:00Z", "end": "2026-01-01T01:00:00Z"}


def test_diagnostic_request_dispatches_to_typed_log_query():
    request = TypeAdapter(DiagnosticRequest).validate_python(
        {"kind": "logs", "service": "checkout", "contains": "timeout", **WINDOW}
    )
    assert isinstance(request, LogSearch)
    assert request.limit == 25


@pytest.mark.parametrize(
    "extra", [{"limit": 101}, {"end": WINDOW["start"]}, {"start": "2026-01-01T00:00:00"}]
)
def test_diagnostic_query_rejects_invalid_bounds(extra):
    with pytest.raises(ValidationError):
        LogSearch.model_validate({"service": "checkout", **WINDOW, **extra})


def test_unlisted_recovery_action_is_rejected():
    with pytest.raises(ValidationError):
        RecoveryAction.model_validate({"kind": "custom_command", "service": "checkout"})


def test_state_starts_without_evidence_or_recovery():
    state = InvestigationState(alert=Alert(run_id="smoke", service="checkout", summary="slow"))
    assert state.status == "investigating"
    assert state.rounds_used == state.calls_used == 0
    assert state.evidence == ()
    assert state.recovery_preview is None
