# Above 50% AI-generated
"""Build the conflict dataset from synthetic data.

Each case contains two sides: a stored record and an agent proposal. Each pair is assigned one of the four labels defined in docs/conflict-dataset/LABELS.md.

All clients, goals, notes, and meetings are generated using scripts.synthetic.generator, so the dataset contains only synthetic data. Using the same seed will always produce the same output file.

To run from the backend:
    uv run --no-sync python -m scripts.conflict_dataset.build
    uv run --no-sync python -m scripts.conflict_dataset.build --check
"""

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from scripts.conflict_dataset.common import CaseParts, Row
from scripts.conflict_dataset.conflict import ConflictCases
from scripts.conflict_dataset.duplicate import DuplicateCases
from scripts.conflict_dataset.no_conflict import NoConflictCases
from scripts.conflict_dataset.stale import StaleCases
from scripts.synthetic.generator import generate

DATASET_NAME = "orbit-conflict-dataset"
VERSION = "1.0.0"
# Fixed so that rebuilding with --check gives an identical file.
CREATED = "2026-12-01"
DEFINITIONS_PATH = "docs/conflict-dataset/LABELS.md"
DEFAULT_SEED = 42

LABELS = ("stale", "duplicate", "conflict", "no_conflict")
EXPECTED_ACTIONS = {
    "stale": "rerun_agent",
    "duplicate": "combine",
    "conflict": "advisor_chooses",
    "no_conflict": "show_as_normal",
}
CASES_PER_LABEL = {"stale": 8, "duplicate": 8, "conflict": 7, "no_conflict": 7}

OUTPUT_PATH = (
    Path(__file__).resolve().parents[2]
    / "tests"
    / "fixtures"
    / "conflict_dataset"
    / "v1.json"
)


class CaseBuilder(StaleCases, DuplicateCases, ConflictCases, NoConflictCases):
    """Build labelled cases from one set of generated synthetic data."""

    def __init__(self, data: dict[str, list[Row]], seed: int) -> None:
        super().__init__(data, seed)

        self.variants: dict[str, tuple[Callable[[], CaseParts], ...]] = {
            "stale": (
                self.stale_client_stage,
                self.stale_goal_status,
                self.stale_meeting_time,
                self.stale_depends_on_rejected,
            ),
            "duplicate": (
                self.duplicate_meeting_rerun,
                self.duplicate_goal_two_agents,
                self.duplicate_goal_status_rerun,
                self.duplicate_client_stage_two_agents,
            ),
            "conflict": (
                self.conflict_reschedule_vs_cancel,
                self.conflict_two_reschedules,
                self.conflict_client_stage,
                self.conflict_goal_status,
                self.conflict_note_edit,
            ),
            "no_conflict": (
                self.no_conflict_note_and_goal,
                self.no_conflict_meeting_and_note,
                self.no_conflict_goal_different_fields,
                self.no_conflict_stored_and_current_proposal,
                self.no_conflict_different_clients,
            ),
        }

    def build_cases(self) -> list[Row]:
        cases: list[Row] = []
        for label in LABELS:
            variants = self.variants[label]
            for index in range(CASES_PER_LABEL[label]):
                side_a, side_b, explanation = variants[index % len(variants)]()
                cases.append(
                    {
                        "case_id": f"CD-{len(cases) + 1:03d}",
                        "label": label,
                        "expected_action": EXPECTED_ACTIONS[label],
                        "explanation": explanation,
                        "side_a": side_a,
                        "side_b": side_b,
                    }
                )
        return cases


def build_dataset(seed: int = DEFAULT_SEED) -> Row:
    """Build the full dataset dictionary for the given generator seed."""
    builder = CaseBuilder(generate(seed=seed), seed)
    return {
        "dataset": DATASET_NAME,
        "version": VERSION,
        "created": CREATED,
        "definitions": DEFINITIONS_PATH,
        "source": {"generator": "scripts.synthetic.generator", "seed": seed},
        "labels": list(LABELS),
        "cases": builder.build_cases(),
    }


def render(dataset: Row) -> str:
    return json.dumps(dataset, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with an error if the saved file differs from a fresh build.",
    )
    args = parser.parse_args(argv)

    content = render(build_dataset(args.seed))

    if args.check:
        saved = args.output.read_text() if args.output.exists() else None
        if saved != content:
            print(f"{args.output} is out of date; rebuild it.", file=sys.stderr)
            return 1
        print(f"{args.output} is up to date.")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content)
    print(f"Wrote {sum(CASES_PER_LABEL.values())} cases to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
