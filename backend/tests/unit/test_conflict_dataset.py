# Above 50% AI-generated

import json
from collections import Counter
from datetime import datetime
from typing import Any

import pytest

from scripts.conflict_dataset.build import (
    CASES_PER_LABEL,
    EXPECTED_ACTIONS,
    LABELS,
    OUTPUT_PATH,
    build_dataset,
    render,
)
from scripts.synthetic.generator import generate

Case = dict[str, Any]
Side = dict[str, Any]

EXPECTED_CASE_COUNT = 30

CASE_FIELDS = {
    "case_id",
    "label",
    "expected_action",
    "explanation",
    "side_a",
    "side_b",
}
STORED_FIELDS = {
    "source",
    "target_type",
    "target_id",
    "client_id",
    "values",
    "updated_at",
}
PROPOSAL_FIELDS = {
    "proposal_id",
    "source",
    "target_type",
    "target_id",
    "client_id",
    "action",
    "changes",
    "based_on_updated_at",
    "proposed_at",
    "depends_on",
}

# Target type in the dataset -> table name in the generator output.
TARGET_TABLES = {
    "client": "clients",
    "goal": "goals",
    "note": "notes",
    "meeting": "meetings",
}

ACTIONS = {"create", "update", "reschedule", "cancel"}

REBUILD_HINT = "Rebuild with: uv run --no-sync python -m scripts.conflict_dataset.build"
# Free-text fields are normalized; everything else (dates, times, stages,
# statuses) is compared exactly, as LABELS.md says.
TEXT_FIELDS = {"title", "name", "content", "cancellation_reason"}

# Fixtures


@pytest.fixture(scope="module")
def raw_text() -> str:
    return OUTPUT_PATH.read_text()


@pytest.fixture(scope="module")
def dataset(raw_text: str) -> dict[str, Any]:
    return json.loads(raw_text)


@pytest.fixture(scope="module")
def cases(dataset: dict[str, Any]) -> list[Case]:
    return dataset["cases"]


# Helpers


def sides(case: Case) -> tuple[Side, Side]:
    return case["side_a"], case["side_b"]


def is_stored(side: Side) -> bool:
    return side["source"] == "stored"


def normalize(field: str, value: Any) -> Any:
    """Apply the LABELS.md normalization to text fields only."""
    if field in TEXT_FIELDS and isinstance(value, str):
        return " ".join(value.split()).lower()
    return value


def normalized_changes(side: Side) -> dict[str, Any]:
    return {key: normalize(key, value) for key, value in side["changes"].items()}


# Reference classifier: the LABELS.md decision order written as code.


def is_stale(case: Case) -> bool:
    side_a, side_b = sides(case)
    if any(
        (side.get("depends_on") or {}).get("status") == "rejected"
        for side in (side_a, side_b)
    ):
        return True
    if is_stored(side_a) and side_b["based_on_updated_at"] is not None:
        return datetime.fromisoformat(
            side_b["based_on_updated_at"]
        ) < datetime.fromisoformat(side_a["updated_at"])
    return False


def is_duplicate(case: Case) -> bool:
    side_a, side_b = sides(case)
    if is_stored(side_a):
        return False

    def key(side: Side) -> tuple[Any, ...]:
        return (
            side["target_type"],
            side["target_id"],
            side["client_id"],
            side["action"],
        )

    return key(side_a) == key(side_b) and normalized_changes(
        side_a
    ) == normalized_changes(side_b)


def is_conflict(case: Case) -> bool:
    side_a, side_b = sides(case)
    if is_stored(side_a) or side_a["target_id"] is None:
        return False
    if (side_a["target_type"], side_a["target_id"]) != (
        side_b["target_type"],
        side_b["target_id"],
    ):
        return False
    if side_a["action"] != side_b["action"]:
        return True
    shared_fields = side_a["changes"].keys() & side_b["changes"].keys()
    return any(
        normalize(field, side_a["changes"][field])
        != normalize(field, side_b["changes"][field])
        for field in shared_fields
    )


def classify(case: Case) -> str:
    if is_stale(case):
        return "stale"
    if is_duplicate(case):
        return "duplicate"
    if is_conflict(case):
        return "conflict"
    return "no_conflict"


# Tests


def test_file_is_valid_json(raw_text: str) -> None:
    assert isinstance(json.loads(raw_text), dict)


def test_file_matches_build_script(raw_text: str, dataset: dict[str, Any]) -> None:
    """The committed file is up to date and the build is deterministic."""
    rebuilt = render(build_dataset(dataset["source"]["seed"]))
    assert raw_text == rebuilt, REBUILD_HINT


def test_dataset_has_30_cases(cases: list[Case]) -> None:
    assert len(cases) == EXPECTED_CASE_COUNT


def test_cases_have_required_fields(cases: list[Case]) -> None:
    for case in cases:
        assert set(case) == CASE_FIELDS, case.get("case_id")
        assert case["explanation"].strip(), case["case_id"]
        assert case["expected_action"] == EXPECTED_ACTIONS[case["label"]], case[
            "case_id"
        ]


def test_sides_follow_the_format(cases: list[Case]) -> None:
    for case in cases:
        assert not is_stored(case["side_b"]), f"{case['case_id']}: side_b is stored"
        for side in sides(case):
            expected_fields = STORED_FIELDS if is_stored(side) else PROPOSAL_FIELDS
            assert set(side) == expected_fields, case["case_id"]
            assert side["target_type"] in TARGET_TABLES, case["case_id"]
            if is_stored(side):
                continue
            assert side["action"] in ACTIONS, case["case_id"]
            if side["action"] == "create":
                assert side["target_id"] is None, case["case_id"]
                assert side["based_on_updated_at"] is None, case["case_id"]
            else:
                assert side["target_id"] is not None, case["case_id"]
                assert side["based_on_updated_at"] is not None, case["case_id"]


def test_every_case_has_a_known_label(cases: list[Case]) -> None:
    unknown = {
        case["case_id"]: case["label"] for case in cases if case["label"] not in LABELS
    }
    assert not unknown


def test_all_four_labels_are_used(cases: list[Case]) -> None:
    counts = Counter(case["label"] for case in cases)
    assert set(counts) == set(LABELS)
    assert counts == Counter(CASES_PER_LABEL)


def test_labels_follow_the_decision_order(cases: list[Case]) -> None:
    """Each label matches the LABELS.md rules: stale, duplicate, conflict, none."""
    mismatches = {
        case["case_id"]: {"label": case["label"], "rules_say": classify(case)}
        for case in cases
        if classify(case) != case["label"]
    }
    assert not mismatches


def test_cases_only_use_synthetic_records(
    cases: list[Case], dataset: dict[str, Any]
) -> None:
    """Every client and target id comes from the US-104 generator."""
    data = generate(seed=dataset["source"]["seed"])
    synthetic_ids = {
        target_type: {str(row["id"]) for row in data[table]}
        for target_type, table in TARGET_TABLES.items()
    }
    for case in cases:
        for side in sides(case):
            assert side["client_id"] in synthetic_ids["client"], case["case_id"]
            if side["target_id"] is not None:
                assert side["target_id"] in synthetic_ids[side["target_type"]], case[
                    "case_id"
                ]
