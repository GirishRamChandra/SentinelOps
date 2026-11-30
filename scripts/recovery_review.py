"""Trusted local terminal interface for reviewing and deciding an approval."""

import argparse
import getpass
import json
import os
from pathlib import Path

from sentinelops.orchestration.workflow_state import RunState
from sentinelops.safety.approval import RecoveryApproval, SafetyDenied
from sentinelops.safety.approval_models import ApprovalRequest, Decision, Operator
from sentinelops.simulation.runtime import load_snapshot

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("prepare", "status", "decide", "continue"))
    parser.add_argument("--database", type=Path, default=ROOT / "results/recovery_review.sqlite3")
    parser.add_argument("--request", type=Path, default=ROOT / "results/recovery_request.json")
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--case", default="straightforward")
    args = parser.parse_args()
    secret = os.environ.get("SENTINELOPS_OPERATOR_SECRET", "")
    operator_id = os.environ.get("SENTINELOPS_OPERATOR_ID", "reviewer")
    try:
        service = RecoveryApproval(args.database, secret, operator_id=operator_id)
        if args.operation == "prepare":
            if args.trace is None:
                parser.error("prepare requires --trace")
            trace = json.loads(args.trace.read_bytes())
            run = RunState.model_validate(trace["runs"][args.case]["report"])
            development = json.loads((ROOT / "data/evaluator/development.json").read_bytes())
            if run.scenario_id not in development:
                parser.error("this terminal demo accepts development fixtures only")
            snapshot = load_snapshot(
                (ROOT / "data/runtime" / f"{run.scenario_id}.json").read_bytes()
            )
            request = service.prepare(snapshot, run)
            with args.request.open("x") as output:
                output.write(request.model_dump_json(indent=2) + "\n")
            print(request.model_dump_json(indent=2))
            return
        request = ApprovalRequest.model_validate_json(args.request.read_bytes())
        operator = Operator(
            identifier=operator_id,
            role="human_operator",
            credential=getpass.getpass("Operator credential: "),
        )
        current = service.status(request.binding, operator)
        print(current.model_dump_json(indent=2))
        if args.operation == "decide" and current.status == "pending":
            suffix = request.binding.plan_fingerprint[-12:]
            choice = input(f"Enter approve {suffix}, reject, or cancel: ").strip()
            outcomes = {
                f"approve {suffix}": "approved",
                "reject": "rejected",
                "cancel": "cancelled",
            }
            if choice not in outcomes:
                raise SystemExit("No decision recorded.")
            result = service.resume(
                Decision(binding=request.binding, outcome=outcomes[choice]), operator
            )
            print(result.model_dump_json(indent=2))
        if args.operation == "continue" and current.status == "approved":
            suffix = request.binding.plan_fingerprint[-12:]
            if (
                input(f"Enter resume {suffix} to continue the recorded approval: ").strip()
                != f"resume {suffix}"
            ):
                raise SystemExit("No execution attempted.")
            print(service.continue_approved(request.binding, operator).model_dump_json(indent=2))
    except SafetyDenied as exc:
        raise SystemExit(f"Safety gateway refused the operation ({exc}).") from None


if __name__ == "__main__":
    main()
