import json
from pathlib import Path
from uuid import uuid4

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")

from streamlit.testing.v1 import AppTest  # noqa: E402

from sentinelops.dashboard import backend  # noqa: E402
from sentinelops.orchestration.workflow_state import RunState  # noqa: E402
from sentinelops.safety.approval import RecoveryApproval, SafetyDenied  # noqa: E402

APP = Path(__file__).parents[1] / "src/sentinelops/dashboard/app.py"
CASE = next(iter(backend.SCENARIOS))
CREDENTIAL = "test-only-synthetic-approval-credential"


def by_label(elements, label):
    return next(element for element in elements if element.label == label)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(backend, "connectivity", lambda: "Offline")
    return AppTest.from_file(str(APP), default_timeout=10).run()


def test_all_eight_pages_and_recorded_mode(app):
    pages = app.radio(key="page_route").options
    assert len(pages) == 8
    for name in pages:
        app.radio(key="page_route").set_value(name).run()
        assert not app.exception
        assert app.title[0].value == name
    app.radio(key="page_route").set_value("Incident Investigation").run()
    assert any("existing development trace" in item.value for item in app.info)
    assert not any(item.label == "Start live investigation" for item in app.button)


def test_recorded_references_and_execution_are_resolved():
    report, timeline, session, audit = backend.recorded(CASE)
    fixture = backend.scenario(CASE)
    ids = {row.evidence_id for row in fixture.records}
    diagnosis = report["verified"]
    assert set(diagnosis["evidence_ids"] + diagnosis["contrary_ids"]) <= ids
    assert session["result"]["verification"]["outcome"] == "complete"
    assert timeline[-1]["event"] == "termination"
    assert any(event["event"] == "approval_approved" for event in audit)


def test_live_unavailable_has_explicit_recorded_fallback(app):
    app.radio(key="page_route").set_value("Incident Investigation").run()
    app.selectbox(key="application_mode").set_value("Live Investigation").run()
    by_label(app.button, "Start live investigation").click().run()
    assert any("Recorded mode remains available" in item.value for item in app.warning)
    assert not app.session_state["_workspace"].jobs


def test_frozen_analysis_displays_correct_terminal_counts_and_missing(app, monkeypatch):
    app.radio(key="page_route").set_value("Experimental Analytics").run()
    assert by_label(app.metric, "Terminal records").value == "60"
    by_label(app.selectbox, "Evaluation split").set_value("Development").run()
    assert by_label(app.metric, "Terminal records").value == "40"
    monkeypatch.setattr(backend, "read_json", lambda _: None)
    app.run()
    assert not app.exception and "unavailable" in app.error[0].value


def test_recorded_artifacts_missing_shows_warning(app, monkeypatch):
    monkeypatch.setattr(backend, "recorded", lambda _: (None, [], None, []))
    app.radio(key="page_route").set_value("Evidence Explorer").run()
    assert not app.exception and any("unavailable" in item.value for item in app.warning)
    assert int(by_label(app.metric, "Filtered records").value) > 0


def test_sanitized_exports_and_integrity(tmp_path, monkeypatch):
    monkeypatch.setenv("SENTINELOPS_OPERATOR_SECRET", CREDENTIAL)
    rows = [
        {
            "observation": f"secret={CREDENTIAL}",
            "password": "abc",
            "formula": "=SUM(1)",
            "expected_recovery": ["private"],
        }
    ]
    assert CREDENTIAL not in backend.as_json(rows)
    assert "private" not in backend.as_json(rows)
    assert "'=SUM(1)" in backend.as_csv(rows)
    assert "password" not in backend.as_csv(rows)
    assert backend.verify_files(tmp_path, "missing.json")[1]
    assert backend.verify_files(backend.ROOT / "data", "manifest.json", dataset=True) == (74, [])
    assert backend.verify_files(backend.ROOT, "deploy/public_manifest.json") == (13, [])
    archive = backend.ROOT / "results/task_07"
    if (archive / "artifact_manifest.json").is_file():
        assert backend.verify_files(archive, "artifact_manifest.json") == (820, [])


def prepared_runner(name, database):
    """Test seam. Use a real frozen report with a fresh run ID and approval database."""
    report, *_ = backend.recorded(name)
    report["alert"]["run_id"] = uuid4().hex
    run = RunState.model_validate(report)
    gate = RecoveryApproval(database, CREDENTIAL)
    approval = gate.prepare(backend.scenario(name), run)
    return run, approval


def test_authenticated_approval_rejection_replay_and_browser_isolation(monkeypatch):
    monkeypatch.setenv("SENTINELOPS_OPERATOR_SECRET", CREDENTIAL)
    monkeypatch.delenv("SENTINELOPS_OPERATOR_ID", raising=False)
    left, right = backend.Workspace(), backend.Workspace()
    first, second = left.start(CASE, prepared_runner), right.start(CASE, prepared_runner)
    for job in (first, second):
        job.thread.join(10)
        assert job.error is None
        assert job.result and job.request.preview.status == "applied"
    assert first.database != second.database
    assert first.request.binding.session_id != second.request.binding.session_id
    with pytest.raises(SafetyDenied):
        left.decide(CASE, "approved", "invalid")
    assert backend.scenario(CASE).services == prepared_source()
    assert left.decide(CASE, "approved", CREDENTIAL).status == "executed"
    assert right.decide(CASE, "rejected", CREDENTIAL).status == "rejected"
    with pytest.raises(SafetyDenied):
        left.decide(CASE, "approved", CREDENTIAL)
    rows = backend.audit_rows(first.database)
    names = {row["event"] for row in rows}
    assert {"safety_violation", "approval_approved", "post_recovery_verified"} <= names
    assert CREDENTIAL not in json.dumps(rows)


def prepared_source():
    raw = json.loads(
        (backend.ROOT / "data/runtime" / f"{backend.SCENARIOS[CASE]}.json").read_bytes()
    )
    from sentinelops.simulation.schemas import ServiceState

    return tuple(ServiceState.model_validate(state) for state in raw["services"])


@pytest.mark.parametrize(("button", "status"), [("Reject", "rejected"), ("Approve", "executed")])
def test_dashboard_review_form_requires_explicit_operator_decision(
    app, monkeypatch, button, status
):
    monkeypatch.setenv("SENTINELOPS_OPERATOR_SECRET", CREDENTIAL)
    monkeypatch.delenv("SENTINELOPS_OPERATOR_ID", raising=False)
    task = app.session_state["_workspace"].start(CASE, prepared_runner)
    task.thread.join(10)
    assert task.request is not None
    app.selectbox(key="application_mode").set_value("Live Investigation").run()
    app.radio(key="page_route").set_value("Recovery Control Center").run()
    by_label(app.text_input, "Local operator credential").set_value(CREDENTIAL)
    by_label(app.button, "Approve").click().run()
    assert app.error and task.view is None
    by_label(app.text_input, "Local operator credential").set_value(CREDENTIAL)
    if button == "Approve":
        by_label(
            app.checkbox, "I authorize this exact plan to change the isolated synthetic state."
        ).check()
    by_label(app.button, button).click().run()
    assert not app.exception and task.view.status == status
    assert CREDENTIAL not in backend.as_json(task.view.model_dump(mode="json"))


def test_public_mode_refuses_live_and_operator_even_with_credentials(monkeypatch):
    monkeypatch.setenv("SENTINELOPS_PUBLIC_RECORDED", "1")
    monkeypatch.setenv("SENTINELOPS_OPERATOR_SECRET", CREDENTIAL)

    def reject_network(*args, **kwargs):
        pytest.fail("Recorded-only mode contacted an inference provider")

    monkeypatch.setattr(backend, "OllamaProvider", reject_network)
    public = AppTest.from_file(str(APP), default_timeout=10).run()
    assert public.selectbox(key="application_mode").options == ["Recorded Demonstration"]
    for page in public.radio(key="page_route").options:
        public.radio(key="page_route").set_value(page).run()
        assert not public.exception
    by_label(public.button, "Verify frozen artifacts").click().run()
    assert by_label(public.metric, "Demo bundle").value == "13 / 13"
    workspace = public.session_state["_workspace"]
    with pytest.raises(SafetyDenied, match="recorded_only"):
        workspace.start(CASE)
    with pytest.raises(SafetyDenied, match="recorded_only"):
        workspace.decide(CASE, "approved", CREDENTIAL)
    with pytest.raises(SafetyDenied, match="recorded_only"):
        backend.run_live(CASE, Path(workspace.directory.name) / "forbidden.sqlite3")
