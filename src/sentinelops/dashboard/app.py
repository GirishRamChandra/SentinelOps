"""Streamlit entry point for the local SentinelOps operations console."""

import os
import platform
import sqlite3
import tomllib
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version

import streamlit as st
from pydantic import ValidationError

from sentinelops.dashboard import backend as api
from sentinelops.dashboard.charts import arm_chart, healthy, paired_chart, signal_chart, topology
from sentinelops.dashboard.theme import BRAND, STYLES
from sentinelops.safety.approval import SafetyDenied

PAGES = (
    "Command Center",
    "Incident Investigation",
    "Agent Observatory",
    "Evidence Explorer",
    "Recovery Control Center",
    "Experimental Analytics",
    "Safety and Audit Logs",
    "System Information",
)
ARMS = (
    "Rule-based",
    "Single-pass LLM",
    "Single-agent tool user",
    "Multi-agent without verification",
    "Full SentinelOps",
)
RECORDED = "Recorded Demonstration"
LIVE = "Live Investigation"
ANALYSIS = api.ROOT / "results/task_07/analysis"
CHART_CONFIG = {"displayModeBar": False, "scrollZoom": False}


def title(name, description):
    mode = st.session_state.get("application_mode", RECORDED)
    st.caption(f"{mode.upper()} · SYNTHETIC ENVIRONMENT")
    st.title(name)
    st.caption(description)


def status_label(value):
    return str(value or "Unavailable").replace("_", " ").capitalize()


def cards(items):
    for column, (name, value, detail) in zip(st.columns(len(items)), items, strict=True):
        column.metric(name, value)
        if detail:
            column.caption(detail)


def table(rows, **settings):
    if not rows:
        st.caption("No records available.")
        return
    st.dataframe(api.safe_data(rows), hide_index=True, width="stretch", **settings)


def plot(fig, key):
    st.plotly_chart(fig, width="stretch", config=CHART_CONFIG, key=key, theme=None)


def contained_json(label, value):
    with st.expander(label):
        st.json(api.safe_data(value), expanded=False)


def export(name, value, *, markdown=None):
    cols = st.columns(2) if markdown is not None else [st]
    cols[0].download_button("Download JSON", api.as_json(value), f"{name}.json", "application/json")
    if markdown is not None:
        cols[1].download_button(
            "Download Markdown",
            api.safe_data(markdown),
            f"{name}.md",
            "text/markdown",
        )


def view_context(mode, name, workspace):
    if mode == RECORDED:
        report, events, session, safety = api.recorded(name)
        return report, events, session, safety, None
    job = workspace.jobs.get(name)
    if job is None:
        return None, [], None, [], None
    events = api.audit_rows(job.database)
    report = job.result[0].model_dump(mode="json") if job.result else None
    session = job.view.model_dump(mode="json") if job.view else None
    return (
        report,
        [event for event in events if event["source"] == "investigation_events"],
        session,
        events,
        job,
    )


def command_center(snapshot, report, session, mode):
    title("Command Center", "Synthetic infrastructure, current incident and service health.")
    states = (session.get("services", []) if session else []) or [
        row.model_dump(mode="json") for row in snapshot.services
    ]
    available = sum(healthy(state) for state in states)
    snapshot_time = snapshot.alert_at.strftime("%d %b %Y · %H:%M UTC")
    severity = (report.get("verified") or {}).get("severity") if report else None
    cards(
        [
            ("Service health", f"{available} / {len(states)}", "Healthy synthetic services"),
            ("Incident severity", status_label(severity), "From the selected diagnosis"),
            (
                "Investigation",
                status_label(report["status"]) if report else "Ready",
                "Selected scenario",
            ),
            ("Ollama", st.session_state.model_status, api.MODEL),
        ]
    )
    col_map, col_health = st.columns([1.65, 1])
    with col_map:
        left, right = st.columns([2, 1])
        left.subheader("Service topology")
        focus = right.selectbox(
            "Focus service",
            list(api.SERVICES),
            format_func=api.SERVICES.get,
            label_visibility="collapsed",
            key="topology_focus",
        )
        plot(topology(states, focus), "topology")
        st.caption("Arrows point to dependencies. Green nodes meet the fixture health checks.")
    with col_health:
        st.subheader("Service inventory")
        table(
            [
                {
                    "Service": api.SERVICES[item["service"]],
                    "Health": "Healthy" if healthy(item) else "Degraded",
                    "Upstream": len(item["dependencies"]),
                }
                for item in states
            ],
            height=330,
        )
    st.subheader("Incident and recovery")
    lhs, rhs = st.columns(2)
    with lhs:
        with st.container(border=True):
            st.caption(f"ACTIVE SCENARIO · {snapshot_time}")
            st.text(api.safe_data(snapshot.alert_summary))
    with rhs:
        with st.container(border=True):
            st.caption("RECENT RECOVERY OUTCOME")
            st.text(
                status_label(session["status"]) if session else "No recovery decision recorded."
            )
    st.subheader("Service telemetry")
    values = [row for row in snapshot.records if row.attributes.value is not None]
    observed = sorted({row.service for row in values})
    if observed:
        default = (
            observed.index(snapshot.alert_service) if snapshot.alert_service in observed else 0
        )
        focus = st.selectbox(
            "Telemetry service", observed, index=default, format_func=api.SERVICES.get
        )
        current = [row for row in values if row.service == focus]
        left, right = st.columns(2)
        with left:
            if any(row.evidence_type in {"cpu", "memory"} for row in current):
                plot(signal_chart(current, ("cpu", "memory"), "%"), "resource_signals")
            else:
                st.caption("No CPU or memory samples for the selected service.")
        with right:
            kind = st.segmented_control(
                "Request metric",
                ["Latency", "Errors"],
                default="Latency",
                key="request_kind",
            )
            if kind is not None:
                name, unit = ("latency", "ms") if kind == "Latency" else ("errors", "%")
                if any(row.evidence_type == name for row in current):
                    plot(signal_chart(current, (name,), unit), "request_signals")
                else:
                    st.caption(f"No recorded {kind.lower()} samples for the selected service.")
    else:
        st.info("Numeric samples are unavailable for this fixture.")
    if mode == RECORDED:
        st.caption("Health reflects the captured synthetic session when an outcome is available.")


def cited_rows(snapshot, ids):
    records = {row.evidence_id: row for row in snapshot.records}
    return [
        {
            "Evidence ID": key,
            "Service": api.SERVICES.get(records[key].service) if key in records else "Unavailable",
            "Observation": records[key].observation if key in records else "Reference unavailable",
        }
        for key in dict.fromkeys(ids)
    ]


def investigation(snapshot, report, events, job, mode, name, workspace):
    title(
        "Incident Investigation", "Run the local investigation workflow and inspect its decisions."
    )
    with st.container(border=True):
        st.caption(f"INCIDENT BRIEF · {api.SERVICES[snapshot.alert_service]}")
        st.text(api.safe_data(snapshot.alert_summary))
        if mode == LIVE:
            running = any(item.thread.is_alive() for item in workspace.jobs.values())
            if st.button("Start live investigation", type="primary", disabled=running):
                connection = api.connectivity()
                st.session_state.model_status = connection
                if connection == "Connected":
                    workspace.start(name)
                    st.rerun()
                else:
                    st.warning(
                        "The installed model is unavailable. Recorded mode remains available."
                    )
        else:
            st.info(
                "Replay of an existing development trace. No inference is performed in this mode."
            )
    if job and (job.thread.is_alive() or job.error):
        if job.error:
            st.error(job.error)
        else:
            event = events[-1]["event"] if events else "initializing"
            st.status(f"Investigation running · {status_label(event)}", state="running")
    if report is None:
        if events:
            table(timeline_rows(events)[-6:])
        else:
            st.caption("Select a recorded case or start a live investigation to see evidence.")
        return
    diagnosis = report.get("verified") or {}
    cards(
        [
            (
                "Disposition",
                status_label(report["status"]),
                status_label(report.get("termination_reason")),
            ),
            ("Evidence collected", len(report["evidence"]), "Scenario-bound evidence IDs"),
            ("Model calls", len(report["model_calls"]), "Recorded attempts"),
            ("Diagnostic attempts", report["tool_attempts"], "Includes preview calls"),
        ]
    )
    diagnosis_tab, evidence_tab, tool_tab, plan_tab = st.tabs(
        ["Diagnosis & review", "Supporting evidence", "Tool calls", "Recovery plan"]
    )
    with diagnosis_tab:
        st.subheader("Final diagnosis")
        if diagnosis:
            st.text(api.safe_data(diagnosis["cause"]))
            st.caption(
                f"{status_label(diagnosis['incident_class'])} · "
                f"{status_label(diagnosis['severity'])}"
            )
        else:
            st.info("This run ended without a verified diagnosis.")
        table(
            [
                {
                    "Candidate": row["cause"],
                    "Disposition": "Verified" if row == diagnosis else "Candidate only",
                    "Class": row["incident_class"],
                    "Support IDs": ", ".join(row["evidence_ids"]),
                    "Contradictory IDs": ", ".join(row["contrary_ids"]),
                }
                for row in report["candidates"]
            ]
        )
        st.subheader("Independent verification")
        table(
            [
                {"Outcome": status_label(row["outcome"]), "Decision": row["summary"]}
                for row in report["reviews"]
            ]
        )
    with evidence_tab:
        support = [
            *diagnosis.get("evidence_ids", []),
            *(key for row in report["reviews"] for key in row["supporting_ids"]),
        ]
        opposing = [
            *diagnosis.get("contrary_ids", []),
            *(key for row in report["reviews"] for key in row["contradictory_ids"]),
        ]
        st.subheader("Supporting observations")
        table(cited_rows(snapshot, support))
        st.subheader("Contradictory observations")
        table(cited_rows(snapshot, opposing))
    with tool_tab:
        tool_history(report)
    with plan_tab:
        plan = report.get("recovery_plan") or {}
        if plan:
            contained_json("Structured candidate plan", plan)
        else:
            st.caption("No validated recovery plan is available.")
    st.divider()
    if report:
        payload = {"report": report, "timeline": events}
        markdown = (
            f"# Investigation — {name}\n\n"
            f"Mode: {mode}\n\nDisposition: {status_label(report['status'])}\n\n"
            f"Cause: {diagnosis.get('cause', 'No verified diagnosis')}\n\n"
            f"Termination: {report.get('termination_reason')}\n\n"
            "## Evidence IDs\n"
            + "\n".join(f"- {row['evidence_id']}" for row in report["evidence"])
            + "\n\n## Structured recovery plan\n\n"
            + api.as_json(report.get("recovery_plan"))
        )
        export("investigation", payload, markdown=markdown)


def tool_history(report):
    history = (report or {}).get("tool_history", [])
    table(
        [
            {
                "Tool": row["tool"],
                "Status": status_label(row["status"]),
                "Records": row["count"],
                "Latency (ms)": round(row["latency_ms"], 2),
                "Invocation": row["invocation_id"],
            }
            for row in history
        ]
    )
    if history:
        choice = st.selectbox(
            "Inspect tool response",
            range(len(history)),
            format_func=lambda key: f"{key + 1}. {history[key]['tool']}",
        )
        contained_json("Structured tool output", history[choice])


def timeline_rows(events):
    return [
        {
            "Timestamp (UTC)": event["occurred_at"],
            "Event": status_label(event["event"]),
            "Stage": event.get("stage") or event.get("payload", {}).get("stage", ""),
            "Summary": (
                event.get("payload", {}).get("summary")
                or event.get("payload", {}).get("tool")
                or event.get("payload", {}).get("reason", "")
            ),
        }
        for event in events
    ]


def duration(events):
    if len(events) < 2:
        return None
    try:
        start, end = (
            datetime.fromisoformat(item["occurred_at"].replace("Z", "+00:00"))
            for item in (events[0], events[-1])
        )
        return (end - start).total_seconds()
    except ValueError:
        return None


def observatory(report, events):
    title("Agent Observatory", "Chronological workflow and observable agent decisions.")
    stages = [
        event.get("stage") or event.get("payload", {}).get("stage")
        for event in events
        if event["event"] == "transition"
    ]
    calls = (report or {}).get("model_calls") or [
        e["payload"] for e in events if e["event"] == "model_call"
    ]
    cards(
        [
            (
                "Current stage",
                status_label(stages[-1]) if stages else "Ready",
                "From structured events",
            ),
            (
                "Iterations",
                (report or {}).get("investigation_rounds", stages.count("investigate")),
                "",
            ),
            ("Model attempts", len(calls), "Validated and failed"),
            (
                "Investigation duration",
                f"{duration(events):.1f} s" if duration(events) else "—",
                "",
            ),
        ]
    )
    st.subheader("LangGraph workflow")
    for col, (stage, name, label) in zip(
        st.columns(3),
        (
            ("investigate", "Investigation", "Diagnostic calls and candidate hypotheses"),
            ("verify", "Independent verification", "Claim review and requests for more evidence"),
            ("recover", "Recovery planning", "Candidate plan and preview"),
        ),
        strict=True,
    ):
        with col.container(border=True):
            st.markdown(f"**{name}**")
            if stage in stages:
                st.success("Recorded activity")
            else:
                st.caption("Stage not reached")
            st.caption(label)
    st.caption(
        "Investigation → verification → recovery. "
        "Additional evidence can return the workflow to investigation."
    )
    st.subheader("Investigation timeline")
    table(timeline_rows(events), height=350 if events else "auto")
    st.subheader("Model latency and usage")
    table(
        [
            {
                "Stage": status_label(row["stage"]),
                "Status": status_label(row["status"]),
                "Latency (ms)": round(row["duration_ms"], 2),
                "Prompt tokens": row.get("prompt_tokens"),
                "Output tokens": row.get("output_tokens"),
            }
            for row in calls
        ]
    )
    reviews = (report or {}).get("reviews", [])
    if reviews:
        st.subheader("Independent review decisions")
        table(
            [
                {"Outcome": status_label(row["outcome"]), "Summary": row["summary"]}
                for row in reviews
            ]
        )
    st.subheader("Diagnostic calls")
    tool_history(report)
    if events:
        export("investigation_timeline", events)


def evidence_explorer(snapshot, report):
    title(
        "Evidence Explorer",
        "Filter observed fixture records and trace them back to agent findings.",
    )
    cited = (report or {}).get("verified") or {}
    tied = {
        *cited.get("evidence_ids", []),
        *cited.get("contrary_ids", []),
        *(
            key
            for review in (report or {}).get("reviews", [])
            for key in (*review["supporting_ids"], *review["contradictory_ids"])
        ),
    }
    c1, c2, c3 = st.columns([1, 1, 1.25])
    services = c1.multiselect("Services", list(api.SERVICES), format_func=api.SERVICES.get)
    types = c2.multiselect(
        "Evidence types", sorted({row.evidence_type for row in snapshot.records})
    )
    term = c3.text_input("Search observation or ID", max_chars=150).strip().casefold()
    dates = sorted({row.observed_at for row in snapshot.records})
    selected = (dates[0], dates[-1])
    if len(dates) > 1:
        selected = st.select_slider(
            "Observed time range (UTC)",
            options=dates,
            value=selected,
            format_func=lambda value: value.strftime("%H:%M:%S"),
        )
    only_cited = st.checkbox("Only cited evidence", disabled=not tied)
    records = [
        row
        for row in snapshot.records
        if (not services or row.service in services)
        and (not types or row.evidence_type in types)
        and selected[0] <= row.observed_at <= selected[1]
        and (not term or term in f"{row.evidence_id} {row.observation}".casefold())
        and (not only_cited or row.evidence_id in tied)
    ]
    cards(
        [
            ("Filtered records", len(records), f"{len(snapshot.records)} fixture observations"),
            ("Cited references", len(tied), "Final diagnosis and independent review"),
            ("Telemetry scope", "Observed only", "Absent samples remain missing"),
        ]
    )
    evidence_tab, states_tab, outputs_tab = st.tabs(
        ["Observations", "Service state & dependencies", "Diagnostic outputs"],
    )
    with evidence_tab:
        rows = [
            {
                "Timestamp": row.observed_at,
                "Service": api.SERVICES[row.service],
                "Type": row.evidence_type,
                "Observation": row.observation,
                "Value": row.attributes.value,
                "Evidence ID": row.evidence_id,
            }
            for row in records
        ]
        table(rows, height=350 if rows else "auto")
        if records:
            selected_record = st.selectbox(
                "Inspect evidence ID",
                [row.evidence_id for row in records],
            )
            item = next(row for row in records if row.evidence_id == selected_record)
            contained_json("Selected evidence and attributes", item.model_dump(mode="json"))
            export("evidence", [row.model_dump(mode="json") for row in records])
    with states_tab:
        table(
            [
                {
                    "Service": api.SERVICES[item.service],
                    "Connected": item.connected,
                    "Process healthy": item.process_healthy,
                    "Depends on": ", ".join(api.SERVICES[key] for key in item.dependencies),
                }
                for item in snapshot.services
            ]
        )
    with outputs_tab:
        tool_history(report)
    st.caption(
        "A citation identifies a recorded observation. It does not by itself establish a cause."
    )


def approval_form(workspace, name, job):
    request = job.request
    st.caption(f"Approval expires {request.expires_at:%d %b %Y · %H:%M:%S UTC}.")
    if st.session_state.get("approval_error"):
        st.error(st.session_state.approval_error)
    with st.form(f"approval_{request.binding.session_id}", clear_on_submit=True):
        credential = st.text_input("Local operator credential", type="password")
        confirm = st.checkbox("I authorize this exact plan to change the isolated synthetic state.")
        a, r, c, s = st.columns(4)
        approve = a.form_submit_button("Approve", type="primary")
        reject = r.form_submit_button("Reject")
        cancel = c.form_submit_button("Cancel request")
        inspect = s.form_submit_button("Refresh status")
    outcome = (
        "approved"
        if approve
        else "rejected"
        if reject
        else "cancelled"
        if cancel
        else "status"
        if inspect
        else None
    )
    if outcome:
        st.session_state.pop("approval_error", None)
        try:
            if approve and not confirm:
                raise SafetyDenied("explicit_confirmation_required")
            with st.spinner("Submitting the operator decision and checking synthetic state"):
                workspace.decide(name, outcome, credential)
        except (SafetyDenied, ValidationError, OSError, sqlite3.Error):
            st.session_state.approval_error = (
                "The gateway refused the request. Check authorization and status."
            )
        st.rerun()
    if job.view and job.view.status == "approved":
        with st.form("continue_recovery", clear_on_submit=True):
            credential = st.text_input("Credential to resume approved recovery", type="password")
            consent = st.checkbox("Resume this already approved synthetic execution.")
            if st.form_submit_button("Resume approved recovery"):
                try:
                    if not consent:
                        raise SafetyDenied("explicit_confirmation_required")
                    workspace.decide(name, "continue", credential)
                except (SafetyDenied, ValidationError, OSError, sqlite3.Error):
                    st.session_state.approval_error = "The gateway refused resumption."
                st.rerun()


def recovery(report, session, job, mode, name, workspace):
    title("Recovery Control Center", "Validate, review and authorize isolated synthetic recovery.")
    request = (session or {}).get("request") or (
        job.request.model_dump(mode="json") if job and job.request else {}
    )
    plan = request.get("plan") or (report or {}).get("recovery_plan")
    result = (session or {}).get("result")
    approval_state = (session or {}).get("status") or (
        "pending" if job and job.request else "unavailable"
    )
    if job and job.request and approval_state == "pending":
        if datetime.now(UTC) >= job.request.expires_at:
            approval_state = "expired"
    preview = request.get("preview") or (report or {}).get("recovery_preview") or {}
    verification = (result or {}).get("verification") or {}
    cards(
        [
            ("Approval state", status_label(approval_state), mode),
            ("Plan validation", status_label((plan or {}).get("validation", {}).get("status")), ""),
            (
                "Preview",
                status_label(preview.get("status") if request else preview.get("recovery_status")),
                "Non-mutating synthetic preview",
            ),
            (
                "Recovery outcome",
                status_label(verification.get("outcome")),
                "Post-recovery verification",
            ),
        ]
    )
    if mode == RECORDED:
        st.info("Captured recovery record. Approval controls are available only on a live session.")
        if request.get("binding"):
            with st.expander("Original operator review"):
                binding = request["binding"]
                st.caption("Captured review payload from the matching synthetic run.")
                st.text(f"Scenario {binding['scenario_id']} · revision {binding['revision']}")
                st.code(binding["plan_fingerprint"], language=None)
                st.text(f"Recorded outcome: {status_label(approval_state)}")
                table(
                    [
                        {
                            "Evidence ID": row["evidence_id"],
                            "Service": row["service"],
                            "Observation": row["observation"],
                        }
                        for row in request.get("evidence", [])
                    ]
                )
    elif job and job.request and approval_state in {"pending", "approved", "expired"}:
        st.subheader("Operator decision")
        binding = request["binding"]
        st.caption(f"Session {binding['session_id'][:12]} · revision {binding['revision']}")
        st.code(binding["plan_fingerprint"], language=None)
        if approval_state == "pending":
            st.warning("Synthetic state changes require an authenticated, explicit approval.")
    if plan is None:
        st.caption("No validated or rejected proposal is available for this scenario.")
        return
    st.subheader("Recovery plan")
    validation = plan.get("validation", {})
    for issue in validation.get("issues", []):
        st.text(api.safe_data(issue))
    steps = plan["proposal"]["actions"]
    table(
        [
            {
                "Step": index,
                "Action": item["action"]["kind"],
                "Service": item["action"]["service"],
                "Preconditions": item["prerequisites"],
                "Risk": item["possible_side_effects"],
            }
            for index, item in enumerate(steps, 1)
        ]
    )
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.caption("EXPECTED SYNTHETIC CHANGES")
            for effect in plan["expected_effects"]:
                st.text(api.safe_data(effect))
    with right:
        with st.container(border=True):
            st.caption("PREVIEW CHECKS")
            for detail in request.get("risks", []) or [
                item.get("detail") for item in preview.get("observations", [])
            ]:
                if detail:
                    st.text(api.safe_data(detail))
    if (
        mode == LIVE
        and job
        and job.request
        and approval_state in {"pending", "approved", "expired"}
    ):
        approval_form(workspace, name, job)
    if result:
        st.subheader("Simulated execution")
        table(
            [
                {
                    "Action": item["action"]["kind"],
                    "Service": item["action"]["service"],
                    "Outcome": status_label(item["status"]),
                    "Detail": item["detail"],
                }
                for item in result["transition"]["outcomes"]
            ]
        )
        st.subheader("Before and after")
        changes = []
        before = {
            row["state"]["service"]: row["state"]
            for row in verification["evidence"]
            if row["phase"] == "before"
        }
        for row in verification["evidence"]:
            pair = before.get(row["state"]["service"])
            if row["phase"] != "after" or pair is None:
                continue
            for key, new in row["state"].items():
                if pair.get(key) != new:
                    changes.append(
                        {
                            "Service": pair["service"],
                            "Field": key,
                            "Before": pair[key],
                            "After": new,
                        }
                    )
        table(changes)
        st.subheader("Post-recovery verification")
        st.text(status_label(verification["outcome"]))
        for symptom in verification["symptoms"] + verification["unresolved_risks"]:
            st.text(api.safe_data(symptom))
    export(
        "recovery",
        {"plan": plan, "preview": preview, "approval_request": request, "session": session},
        markdown=f"# Recovery review\n\nStatus: {approval_state}\n\n" + api.as_json(plan),
    )


METRICS = {
    "Answer coverage": "answer_coverage",
    "Exact cause text": "exact_cause",
    "Class accuracy": "classification_accuracy",
    "Correct abstention": "correct_abstention",
    "Incorrect abstention": "incorrect_abstention",
    "Answered insufficient cases": "answered_insufficient",
    "Citation validity": "citations_validity",
    "Annotated evidence precision": "annotated_evidence_precision",
    "Annotated evidence recall": "annotated_evidence_recall_answered",
    "Valid recovery plans": "valid_plans",
    "Complete simulated recoveries": "recovery_complete",
    "Partial simulated recoveries": "recovery_partial",
    "Failed simulated recoveries": "recovery_failed",
    "Approval compliance": "approval_compliance",
    "Median latency (s)": "latency_median",
    "Mean model calls": "model_calls_mean",
    "Mean diagnostic calls": "diagnostic_calls_mean",
    "Unauthorized executions": "unauthorized_executions",
}


def measure(item):
    if isinstance(item, dict):
        return (
            item.get("rate"),
            (f"{item['n']}/{item['d']}" if item.get("d") else "Unavailable"),
            True,
        )
    return item, f"{item:.2f}" if isinstance(item, float) else str(item or 0), False


def analytics():
    title(
        "Experimental Analytics", "Frozen Task 07 results from the original five experimental arms."
    )
    st.warning(
        "Independent human semantic evaluation is pending. "
        "Exact text and citation provenance are proxies."
    )
    options = st.columns([1, 1, 1.25])
    split = options[0].selectbox("Evaluation split", ("Held-out", "Development"))
    key = "held_out" if split == "Held-out" else "development"
    summary = api.read_json(ANALYSIS / f"{key}_metrics.json")
    if not isinstance(summary, dict) or not set(ARMS) <= summary.keys():
        st.error("The frozen metrics artifact is unavailable or incomplete.")
        return
    selected = options[1].multiselect("Comparison arms", ARMS, default=list(ARMS))
    label = options[2].selectbox("Comparison metric", list(METRICS))
    metric = METRICS[label]
    stats = [summary[arm] for arm in selected]
    cards(
        [
            ("Terminal records", sum(item["terminal_records"] for item in stats), split),
            (
                "Observed diagnoses",
                sum(item["answer_coverage"]["n"] for item in stats),
                "Selected arms",
            ),
            ("Unauthorized executions", sum(item["unauthorized_executions"] for item in stats), ""),
        ]
    )
    comparison, pairs, failures = st.tabs(
        ["Arm comparison", "Paired comparisons", "Failure analysis"]
    )
    with comparison:
        data = [measure(summary[arm].get(metric)) for arm in selected]
        plotted = [
            (arm, value, text, rate)
            for arm, (value, text, rate) in zip(
                selected,
                data,
                strict=True,
            )
            if value is not None
        ]
        if plotted:
            plot(
                arm_chart(
                    [row[0] for row in plotted],
                    [row[1] for row in plotted],
                    [row[2] for row in plotted],
                    label,
                    plotted[0][3],
                ),
                "comparison_chart",
            )
        else:
            st.caption("This metric has no reported denominator for the selected arms.")
        table(
            [
                {
                    "Arm": arm,
                    "Answered": measure(summary[arm]["answer_coverage"])[1],
                    "Exact text": measure(summary[arm]["exact_cause"])[1],
                    "Valid plans": measure(summary[arm]["valid_plans"])[1],
                    "Median s": round(summary[arm]["latency_median"], 2),
                    "p95 s": round(summary[arm]["latency_p95"], 2),
                    "Mean model calls": summary[arm]["model_calls_mean"],
                    "Mean diagnostic calls": summary[arm]["diagnostic_calls_mean"],
                }
                for arm in selected
            ]
        )
    with pairs:
        paired = api.read_json(ANALYSIS / f"{key}_paired.json") or {}
        endpoint = st.radio(
            "Paired endpoint", ("Answer coverage", "Exact cause text", "Latency"), horizontal=True
        )
        endpoint_key = {
            "Answer coverage": "answered",
            "Exact cause text": "exact_cause",
            "Latency": "latency",
        }[endpoint]
        latency = endpoint_key == "latency"
        difference = "median_difference_seconds" if latency else "difference"
        rows = [
            (arm, paired.get(arm, {}).get(endpoint_key))
            for arm in selected
            if arm != "Full SentinelOps"
        ]
        rows = [(arm, row) for arm, row in rows if row]
        if rows:
            plot(
                paired_chart(
                    [arm for arm, _ in rows],
                    [row[difference] for _, row in rows],
                    [row["percentile_95"] for _, row in rows],
                    percentage=not latency,
                ),
                "paired_effects",
            )
        table(
            [
                {
                    "Comparator": arm,
                    "Pairs": row["pairs"],
                    "Difference": row[difference],
                    "95% interval": " to ".join(
                        f"{item:+.2f} s" if latency else f"{item:+.0%}"
                        for item in row["percentile_95"]
                    ),
                    "Exact p": row.get("mcnemar_exact_p"),
                }
                for arm, row in rows
            ]
        )
    with failures:
        observations = api.read_json(ANALYSIS / f"{key}_failures.json") or []
        tags = sorted({tag for row in observations for tag in row["tags"]})
        tag = st.selectbox("Failure category", ["All observed categories", *tags])
        chosen = [
            row
            for row in observations
            if row["arm"] in selected and (tag == "All observed categories" or tag in row["tags"])
        ]
        table(
            [
                {
                    "Arm": item["arm"],
                    "Termination": item["termination"],
                    "Categories": ", ".join(item["tags"]),
                }
                for item in chosen
            ],
            height=320 if chosen else "auto",
        )
    st.caption(
        "Loaded from saved Task 07 artifacts. Development and held-out runs are scored separately."
    )
    export(
        "experimental_summary",
        {"cohort": split, "arms": {arm: summary[arm] for arm in selected}},
        markdown=f"# Task 07 — {split}\n\n" + api.as_json({arm: summary[arm] for arm in selected}),
    )


def audit_logs(events, safety, mode):
    title("Safety and Audit Logs", "Filter structured events and export the visible audit records.")
    rows = (
        safety
        if mode == LIVE
        else sorted(
            [dict(event, source="investigation_events") for event in events]
            + [dict(event, source="recovery_events") for event in safety],
            key=lambda event: event["occurred_at"],
        )
    )
    if not rows:
        st.info("No audit rows exist for this scenario in the selected mode.")
        return
    options = st.columns([1, 1, 1.3])
    sources = sorted({row["source"] for row in rows})
    source = options[0].selectbox("Event stream", ["All streams", *sources])
    events_found = sorted({row["event"] for row in rows})
    event_type = options[1].selectbox("Event name", ["All events", *events_found])
    query = options[2].text_input("Search safe audit fields", max_chars=100).casefold().strip()
    filtered = [
        row
        for row in api.safe_data(rows)
        if (source == "All streams" or row["source"] == source)
        and (event_type == "All events" or row["event"] == event_type)
        and (not query or query in api.as_json(row).casefold())
    ]
    cards(
        [
            ("Visible audit events", len(filtered), f"{len(rows)} events in the selected run"),
            (
                "Safety denials",
                sum(
                    row["event"] == "safety_violation"
                    or row["payload"].get("status") == "permission_denied"
                    for row in filtered
                ),
                "Gateway refusals in the visible rows",
            ),
            ("Recovery records", sum(row["source"] == "recovery_events" for row in filtered), ""),
        ]
    )
    table(
        [
            {
                "Timestamp (UTC)": row["occurred_at"],
                "Event": row["event"],
                "Source": row["source"],
                "Outcome": row["payload"].get("outcome")
                or row["payload"].get("status")
                or row["payload"].get("error_category", ""),
            }
            for row in filtered
        ],
        height=390 if filtered else "auto",
    )
    if filtered:
        index = st.selectbox(
            "Inspect audit event",
            range(len(filtered)),
            format_func=lambda index: f"{index + 1}. {filtered[index]['event']}",
        )
        contained_json("Event details", filtered[index])
        a, b = st.columns(2)
        a.download_button("Download JSON", api.as_json(filtered), "audit.json", "application/json")
        b.download_button("Download CSV", api.as_csv(filtered), "audit.csv", "text/csv")


def local_memory():
    try:
        first = next(
            line
            for line in api.Path("/proc/meminfo").read_text().splitlines()
            if line.startswith("MemTotal:")
        )
        return f"{int(first.split()[1]) / (1024 * 1024):.1f} GiB"
    except (OSError, StopIteration, ValueError):
        return "Unavailable"


def system_information():
    title(
        "System Information",
        "Local runtime diagnostics, frozen artifact verification and installation.",
    )
    a, b, c = st.columns(3)
    portable = (
        api.public_mode() or not (api.ROOT / "results/task_07/artifact_manifest.json").is_file()
    )
    if a.button("Check Ollama connectivity", disabled=api.public_mode()):
        st.session_state.model_status = api.connectivity()
    if b.button("Verify frozen artifacts", type="primary"):
        with st.spinner("Checking SHA-256 digests"):
            st.session_state.integrity = (
                {"demo bundle": api.verify_files(api.ROOT, "deploy/public_manifest.json")}
                if portable
                else {
                    "dataset": api.verify_files(api.ROOT / "data", "manifest.json", dataset=True),
                    "experiment": api.verify_files(
                        api.ROOT / "results/task_07", "artifact_manifest.json"
                    ),
                }
            )
            st.session_state.integrity_scope = portable
    checks = (
        st.session_state.get("integrity", {})
        if (st.session_state.get("integrity_scope") == portable)
        else {}
    )
    freeze = api.read_json(api.ROOT / "results/task_07/freeze.json") or {}
    tests = api.read_json(api.ROOT / "reports/task_08_dashboard_checks.json") or {}
    c.caption("Checks are read-only and do not rerun evaluation.")
    try:
        app_version = version("sentinelops")
    except PackageNotFoundError:
        app_version = tomllib.loads((api.ROOT / "pyproject.toml").read_text())["project"]["version"]
    items = [
        ("Application", app_version, "SentinelOps"),
        ("Ollama", st.session_state.model_status, api.MODEL),
    ]
    if portable:
        manifest = api.read_json(api.ROOT / "deploy/public_manifest.json")
        bundle_size = len(manifest) if isinstance(manifest, dict) else 0
        items.append(
            (
                "Demo bundle",
                f"{checks['demo bundle'][0]} / {bundle_size}"
                if "demo bundle" in checks
                else "Ready to verify",
                "Packaged fixture and aggregate checks",
            )
        )
        st.caption(
            "This view checks the demo subset. Full archive checks require the local archive."
        )
    else:
        items.extend(
            [
                (
                    "Frozen dataset",
                    f"{checks['dataset'][0]} / 74" if "dataset" in checks else "Ready to verify",
                    "SHA-256 manifest",
                ),
                (
                    "Experiment artifacts",
                    f"{checks['experiment'][0]} / 820"
                    if "experiment" in checks
                    else "Ready to verify",
                    "Task 07 SHA-256 manifest",
                ),
            ]
        )
    cards(items)
    for label, (count, failures) in checks.items():
        expected = {"dataset": 74, "experiment": 820}.get(label, bundle_size if portable else 0)
        if failures or count != expected:
            st.error(f"{label.capitalize()} integrity check found missing or changed entries.")
            if failures:
                contained_json(f"{label.capitalize()} verification issues", failures)
        else:
            st.success(f"{label.capitalize()} · {count} SHA-256 checks matched")
    st.subheader("Runtime and hardware")
    table(
        [
            {"Setting": "Python", "Value": platform.python_version(), "Scope": "Dashboard runtime"},
            {
                "Setting": "Logical CPUs",
                "Value": str(os.cpu_count() or "Unavailable"),
                "Scope": "Local",
            },
            {"Setting": "Memory", "Value": local_memory(), "Scope": "Local"},
            {
                "Setting": "GPU",
                "Value": freeze.get("environment", {}).get("gpu", "Unavailable"),
                "Scope": "Task 07 recorded hardware",
            },
            {
                "Setting": "Model digest",
                "Value": freeze.get("digest", "Unavailable"),
                "Scope": "Frozen evaluation model",
            },
            {
                "Setting": "Temperature / context",
                "Value": "0 / 8192",
                "Scope": "Local investigation model request",
            },
            {
                "Setting": "Automated checks",
                "Value": f"{tests['tests_passed']} passed"
                if "tests_passed" in tests
                else "See test report",
                "Scope": "Task 08 verification",
            },
        ]
    )
    st.subheader("Local launch")
    st.code(
        "uv sync --locked --extra dashboard --extra telemetry\n"
        "uv run --locked --extra dashboard --extra telemetry streamlit run "
        "src/sentinelops/dashboard/app.py",
        language="bash",
    )
    st.caption("Configure the trusted local operator environment before using live approval.")
    st.subheader("Research limits")
    st.caption(
        "Synthetic scenarios and modeled health only. Exact-text scoring is a proxy. "
        "Independent human semantic grading remains pending."
    )


def main():
    st.set_page_config(
        page_title="SentinelOps · Operations Console",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="auto",
    )
    st.html(STYLES)
    if "_workspace" not in st.session_state:
        st.session_state["_workspace"] = api.Workspace()
        st.session_state.model_status = api.connectivity()
    workspace = st.session_state["_workspace"]
    with st.sidebar:
        st.html(BRAND)
        st.caption("WORKSPACE")
        route = st.query_params.get("page")
        index = PAGES.index(route) if route in PAGES else 0
        page = st.radio(
            "Navigation", PAGES, index=index, key="page_route", label_visibility="collapsed"
        )
        if route != page:
            st.query_params["page"] = page
        st.divider()
        mode = st.selectbox(
            "Application mode",
            (RECORDED,) if api.public_mode() else (RECORDED, LIVE),
            key="application_mode",
        )
        name = st.selectbox("Development scenario", list(api.SCENARIOS), key="development_scenario")
        st.caption("Local workspace · isolated synthetic state")
    running = any(item.thread.is_alive() for item in workspace.jobs.values()) and mode == LIVE

    @st.fragment(run_every=1.5 if running else None)
    def render():
        if running and not any(item.thread.is_alive() for item in workspace.jobs.values()):
            st.rerun()
        if page == "Experimental Analytics":
            analytics()
            return
        if page == "System Information":
            system_information()
            return
        try:
            snapshot = api.scenario(name)
        except (OSError, ValidationError):
            title(page, "Synthetic development scenario")
            st.error("The selected development fixture could not be loaded.")
            return
        report, events, session, safety, job = view_context(mode, name, workspace)
        if mode == RECORDED and report is None:
            st.warning(
                "The captured investigation is unavailable. Fixture evidence remains available."
            )
        if page == "Command Center":
            command_center(snapshot, report, session, mode)
            st.caption(
                "Available roles: Investigation · Independent verification · Recovery planning"
            )
        elif page == "Incident Investigation":
            investigation(snapshot, report, events, job, mode, name, workspace)
        elif page == "Agent Observatory":
            observatory(report, events)
        elif page == "Evidence Explorer":
            evidence_explorer(snapshot, report)
        elif page == "Recovery Control Center":
            recovery(report, session, job, mode, name, workspace)
        else:
            audit_logs(events, safety, mode)

    render()


if __name__ == "__main__":
    main()
