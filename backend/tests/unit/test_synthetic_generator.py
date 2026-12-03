# Substantial AI assistance used;
"""Unit tests for scripts.synthetic.generator (no database needed).

Covers determinism, row counts and links, data safety (no real names,
emails or phone numbers), the fixed masking-test clients, goals notes and meetings.
"""

import re
from collections import Counter
from datetime import date, time, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from app.api.v2.schemas.base import validate_north_american_phone
from app.core.security.patterns import EMAIL_PATTERN, PHONE_PATTERN
from scripts.synthetic.fixtures import CLIENT_FIXTURES
from scripts.synthetic.generator import (
    BASE_TIME,
    EMAIL_DOMAIN,
    GOAL_STATUSES,
    GOAL_TEMPLATES,
    ISSUER,
    MAX_BOOKING_LEAD_DAYS,
    MAX_MEETINGS_PER_CLIENT,
    MEETING_DURATIONS_MINUTES,
    MEETING_LOCATIONS,
    MEETING_MODES,
    MEETING_STATUS_CUTOFF,
    MEETING_TEMPLATES,
    NAME_MARKER,
    NOTE_TEMPLATES,
    ONBOARDING_STAGES,
    TABLE_ORDER,
    TIMEZONE,
    generate,
)

SEED = 42
GOAL_DURATIONS = {"short_term", "medium_term", "long_term"}
FICTIONAL_PHONE = re.compile(r"^[2-9]\d{2}-555-01\d{2}$")  # NANP 555-0100..0199


@pytest.fixture(scope="module")
def data():
    """Default synthetic data set; tests must not modify it."""
    return generate(SEED)


def all_rows(data):
    return [row for rows in data.values() for row in rows]


def all_strings(data):
    return [
        value
        for row in all_rows(data)
        for value in row.values()
        if isinstance(value, str)
    ]


# Determinism


def test_same_seed_produces_identical_data(data):
    assert generate(SEED) == data


def test_different_seed_produces_different_data(data):
    assert generate(SEED + 1) != data


def test_tables_follow_insert_order(data):
    assert tuple(data) == TABLE_ORDER


def test_timestamps_are_fixed_not_based_on_current_time(data):
    # Every timestamp is derived from BASE_TIME and nothing is created after
    # the fixed demo "today", so all fall in a fixed window.
    for row in all_rows(data):
        for column in ("created_at", "updated_at", "joined_at"):
            if column in row:
                assert BASE_TIME <= row[column] <= MEETING_STATUS_CUTOFF, (
                    column,
                    row[column],
                )


# Counts and links


def test_default_row_counts(data):
    counts = {table: len(rows) for table, rows in data.items()}
    assert counts["identities"] == 6
    assert counts["organizations"] == 2
    assert counts["subscriptions"] == 2
    assert counts["memberships"] == 6
    assert counts["advisor_profiles"] == 6
    assert counts["clients"] == 30 + len(CLIENT_FIXTURES)


def test_custom_sizes_scale_row_counts():
    custom = generate(SEED, organizations=3, advisors_per_org=2, clients_per_advisor=4)
    assert len(custom["organizations"]) == 3
    assert len(custom["memberships"]) == 6
    assert len(custom["clients"]) == 3 * 2 * 4 + len(CLIENT_FIXTURES)


def test_all_ids_are_unique(data):
    ids = [row["id"] for row in all_rows(data)]
    assert len(ids) == len(set(ids))


def test_each_organization_has_one_default_subscription(data):
    defaults = Counter(
        sub["organization_id"] for sub in data["subscriptions"] if sub["is_default"]
    )
    assert defaults == {org["id"]: 1 for org in data["organizations"]}


def test_organization_owner_is_a_member(data):
    members = {(m["organization_id"], m["identity_id"]) for m in data["memberships"]}
    for org in data["organizations"]:
        assert (org["id"], org["owner_identity_id"]) in members


def test_every_membership_has_an_advisor_profile(data):
    profiles = {p["membership_id"] for p in data["advisor_profiles"]}
    assert {m["id"] for m in data["memberships"]} == profiles


def test_clients_link_to_advisor_and_subscription_in_same_org(data):
    membership_org = {m["id"]: m["organization_id"] for m in data["memberships"]}
    subscription_org = {s["id"]: s["organization_id"] for s in data["subscriptions"]}
    for client in data["clients"]:
        org_id = client["organization_id"]
        assert membership_org[client["primary_advisor_membership_id"]] == org_id
        assert subscription_org[client["subscription_id"]] == org_id


def test_clients_are_not_older_than_their_org_or_advisor(data):
    org_created = {org["id"]: org["created_at"] for org in data["organizations"]}
    advisor_joined = {m["id"]: m["joined_at"] for m in data["memberships"]}
    for client in data["clients"]:
        assert client["created_at"] >= org_created[client["organization_id"]]
        assert (
            client["created_at"]
            >= advisor_joined[client["primary_advisor_membership_id"]]
        )


# Data safety: no real names, emails or phone numbers


def test_identities_use_synthetic_issuer(data):
    assert {identity["issuer"] for identity in data["identities"]} == {ISSUER}


def test_emails_use_reserved_domain_and_are_unique(data):
    emails = [
        row["email"] for table in ("identities", "clients") for row in data[table]
    ]
    assert all(email.endswith(f"@{EMAIL_DOMAIN}") for email in emails)
    assert len(emails) == len(set(emails))


def test_no_real_email_anywhere_in_generated_data(data):
    # Scan every string value, not just email columns.
    for value in all_strings(data):
        for match in EMAIL_PATTERN.finditer(value):
            assert match.group().lower().endswith(f"@{EMAIL_DOMAIN}"), value


def test_no_real_phone_number_anywhere_in_generated_data(data):
    for value in all_strings(data):
        for match in PHONE_PATTERN.finditer(value):
            assert FICTIONAL_PHONE.match(match.group()), value


def test_person_names_carry_synthetic_marker(data):
    names = [
        row["display_name"]
        for table in ("advisor_profiles", "clients")
        for row in data[table]
    ]
    assert names
    assert all(name.endswith(NAME_MARKER) for name in names)


def test_organization_names_are_synthetic(data):
    assert all(org["name"].startswith("Synthetic ") for org in data["organizations"])


def test_client_phones_are_fictional_and_pass_app_validation(data):
    for client in data["clients"]:
        assert FICTIONAL_PHONE.match(client["phone"]), client["phone"]
        assert validate_north_american_phone(client["phone"]) == client["phone"]


def test_client_fields_satisfy_schema_rules(data):
    for client in data["clients"]:
        assert client["onboarding_stage"] in ONBOARDING_STAGES
        assert date(1900, 1, 1) <= client["date_of_birth"] <= BASE_TIME.date()
        assert client["status"] == "active"


# Fixed masking-test clients


def test_client_fixtures_come_first_with_known_values(data):
    for row, fixed in zip(data["clients"], CLIENT_FIXTURES, strict=False):
        assert row["id"] == fixed.id
        assert row["display_name"] == fixed.display_name
        assert row["email"] == fixed.email
        assert row["phone"] == fixed.phone
        assert row["address"] == fixed.address
        assert row["occupation"] == fixed.occupation
        assert row["date_of_birth"] == fixed.date_of_birth
        assert row["onboarding_stage"] == fixed.onboarding_stage.value


def test_client_fixtures_belong_to_first_org_and_advisor(data):
    first_org = data["organizations"][0]["id"]
    first_advisor = data["memberships"][0]["id"]
    for row in data["clients"][: len(CLIENT_FIXTURES)]:
        assert row["organization_id"] == first_org
        assert row["primary_advisor_membership_id"] == first_advisor


def test_client_fixtures_values_do_not_depend_on_seed():
    fields = ("id", "display_name", "email", "phone", "address", "occupation")
    first = generate(SEED)["clients"][: len(CLIENT_FIXTURES)]
    second = generate(SEED + 1)["clients"][: len(CLIENT_FIXTURES)]
    assert [{f: r[f] for f in fields} for r in first] == [
        {f: r[f] for f in fields} for r in second
    ]


def test_client_fixtures_do_not_change_generated_clients(data):
    without_fixed = generate(SEED, include_fixed_clients=False)
    assert data["clients"][len(CLIENT_FIXTURES) :] == without_fixed["clients"]
    assert len(without_fixed["clients"]) == 30


# Goals


def goals_by_client(data):
    grouped = {client["id"]: [] for client in data["clients"]}
    for goal in data["goals"]:
        grouped[goal["client_id"]].append(goal)
    return grouped


def test_every_client_gets_between_one_and_three_goals(data):
    counts = [len(goals) for goals in goals_by_client(data).values()]
    assert all(1 <= count <= 3 for count in counts)


def test_goals_link_to_their_client_org_and_subscription(data):
    clients = {client["id"]: client for client in data["clients"]}
    for goal in data["goals"]:
        client = clients[goal["client_id"]]
        assert goal["organization_id"] == client["organization_id"]
        assert goal["subscription_id"] == client["subscription_id"]


def test_goal_values_satisfy_schema_rules(data):
    template_names = {name for name, _, _ in GOAL_TEMPLATES}
    for goal in data["goals"]:
        assert goal["name"] in template_names
        assert goal["duration"] in GOAL_DURATIONS
        assert goal["status"] in GOAL_STATUSES
        assert "deleted_at" not in goal  # must stay NULL for non-deleted goals


def test_no_client_has_the_same_goal_twice(data):
    for goals in goals_by_client(data).values():
        names = [goal["name"] for goal in goals]
        assert len(names) == len(set(names))


def test_goal_is_not_older_than_its_client(data):
    clients = {client["id"]: client for client in data["clients"]}
    for goal in data["goals"]:
        assert goal["created_at"] >= clients[goal["client_id"]]["created_at"]


def test_goals_do_not_change_other_tables(data):
    without_goals = generate(SEED, goals_per_client=(0, 0))
    assert without_goals["goals"] == []
    for table in TABLE_ORDER:
        if table != "goals":
            assert without_goals[table] == data[table]


def test_exact_goal_count_per_client():
    exact = generate(SEED, goals_per_client=(2, 2))
    assert all(len(goals) == 2 for goals in goals_by_client(exact).values())


# Notes and meetings helpers


def rows_by_client(data, table):
    grouped = {client["id"]: [] for client in data["clients"]}
    for row in data[table]:
        grouped[row["client_id"]].append(row)
    return grouped


def clients_by_id(data):
    return {client["id"]: client for client in data["clients"]}


def assert_other_tables_unchanged(data, other, table):
    for name in TABLE_ORDER:
        if name != table:
            assert other[name] == data[name], name


# Notes


def test_every_client_gets_between_one_and_three_notes(data):
    counts = [len(notes) for notes in rows_by_client(data, "notes").values()]
    assert all(1 <= count <= 3 for count in counts)


def test_notes_are_authored_by_the_clients_advisor(data):
    clients = clients_by_id(data)
    for note in data["notes"]:
        client = clients[note["client_id"]]
        assert note["organization_id"] == client["organization_id"]
        assert note["subscription_id"] == client["subscription_id"]
        # Exactly one author (chk_notes_single_author): a membership, no agent.
        assert note["author_membership_id"] == client["primary_advisor_membership_id"]
        assert "author_agent_id" not in note


def test_note_values_come_from_templates(data):
    templates = set(NOTE_TEMPLATES)
    for note in data["notes"]:
        assert (note["title"], note["content"]) in templates
        assert note.get("deleted_at") is None
        assert "deleted_at" not in note


def test_no_client_has_the_same_note_twice(data):
    for notes in rows_by_client(data, "notes").values():
        titles = [note["title"] for note in notes]
        assert len(titles) == len(set(titles))


def test_note_is_not_older_than_its_client(data):
    clients = clients_by_id(data)
    for note in data["notes"]:
        assert note["created_at"] >= clients[note["client_id"]]["created_at"]


def test_notes_do_not_change_other_tables(data):
    without_notes = generate(SEED, notes_per_client=(0, 0))
    assert without_notes["notes"] == []
    assert_other_tables_unchanged(data, without_notes, "notes")


# Meetings


def meetings_by_advisor(data):
    grouped = {}
    for meeting in data["meetings"]:
        grouped.setdefault(meeting["advisor_membership_id"], []).append(meeting)
    return grouped


def local_start_end(meeting):
    zone = ZoneInfo(TIMEZONE)
    scheduled = meeting["scheduled_range"]
    return scheduled.lower.astimezone(zone), scheduled.upper.astimezone(zone)


def test_every_client_gets_one_or_two_meetings(data):
    counts = [len(items) for items in rows_by_client(data, "meetings").values()]
    assert all(1 <= count <= 2 for count in counts)


def test_meetings_link_to_client_and_their_advisor(data):
    clients = clients_by_id(data)
    for meeting in data["meetings"]:
        client = clients[meeting["client_id"]]
        advisor_id = client["primary_advisor_membership_id"]
        assert meeting["organization_id"] == client["organization_id"]
        assert meeting["subscription_id"] == client["subscription_id"]
        assert meeting["advisor_membership_id"] == advisor_id
        # Exactly one organizer (chk_meetings_single_organizer).
        assert meeting["organizer_membership_id"] == advisor_id
        assert "organizer_agent_id" not in meeting


def test_meeting_values_satisfy_schema_rules(data):
    templates = set(MEETING_TEMPLATES)
    for meeting in data["meetings"]:
        template = (meeting["title"], meeting["category"], meeting["agenda"])
        assert template in templates
        assert meeting["meeting_mode"] in MEETING_MODES
        expected_location = MEETING_LOCATIONS[meeting["meeting_mode"]]
        assert meeting["completion_status"] in {
            "scheduled",
            "rescheduled",
            "completed",
            "no_show",
            "cancelled",
        }
        assert meeting["location_or_platform"] == expected_location
        assert meeting["is_busy"] is True
        assert "deleted_at" not in meeting
        # Generated by the database; must never be inserted.
        assert "scheduled_at" not in meeting
        assert "duration_minutes" not in meeting


def test_meeting_ranges_are_half_open_and_short(data):
    allowed_minutes = set(MEETING_DURATIONS_MINUTES)
    for meeting in data["meetings"]:
        scheduled = meeting["scheduled_range"]
        assert scheduled.bounds == "[)"  # required by the scheduled_range CHECK
        assert scheduled.lower < scheduled.upper
        minutes = (scheduled.upper - scheduled.lower) / timedelta(minutes=1)
        assert minutes in allowed_minutes


def test_no_advisor_has_overlapping_meetings(data):
    # Mirrors excl_meetings_no_advisor_busy_overlap.
    for meetings in meetings_by_advisor(data).values():
        ranges = sorted((m["scheduled_range"] for m in meetings), key=lambda r: r.lower)
        for earlier, later in pairwise(ranges):
            assert earlier.upper <= later.lower


def test_advisor_has_at_most_one_meeting_per_day(data):
    for meetings in meetings_by_advisor(data).values():
        days = [local_start_end(m)[0].date() for m in meetings]
        assert len(days) == len(set(days))


def test_meetings_are_on_weekdays_in_business_hours(data):
    for meeting in data["meetings"]:
        start, end = local_start_end(meeting)
        assert start.weekday() < 5
        assert start.time() >= time(9, 0)
        assert end.time() <= time(16, 30)
        assert start.date() == end.date()


def test_completion_status_follows_fixed_cutoff(data):
    for meeting in data["meetings"]:
        if meeting["scheduled_range"].lower < MEETING_STATUS_CUTOFF:
            assert meeting["completion_status"] in {"completed", "no_show"}
        else:
            assert meeting["completion_status"] == "scheduled"


def test_meeting_is_created_before_it_starts(data):
    clients = clients_by_id(data)
    for meeting in data["meetings"]:
        assert meeting["created_at"] >= clients[meeting["client_id"]]["created_at"]
        assert meeting["created_at"] < meeting["scheduled_range"].lower


def test_meetings_do_not_change_other_tables(data):
    without_meetings = generate(SEED, meetings_per_client=(0, 0))
    assert without_meetings["meetings"] == []
    assert_other_tables_unchanged(data, without_meetings, "meetings")


def test_rejects_more_clients_than_fictional_phone_range():
    with pytest.raises(ValueError, match="generated clients"):
        generate(SEED, organizations=1, advisors_per_org=1, clients_per_advisor=101)


def test_generated_client_phones_are_unique(data):
    phones = [client["phone"] for client in data["clients"]]
    assert len(phones) == len(set(phones))


def test_meetings_booked_within_lead_window_and_not_after_cutoff(data):
    for meeting in data["meetings"]:
        lead_window_end = min(meeting["scheduled_range"].lower, MEETING_STATUS_CUTOFF)
        assert meeting["created_at"] < lead_window_end
        assert lead_window_end - meeting["created_at"] <= timedelta(
            days=MAX_BOOKING_LEAD_DAYS
        )


def test_future_meetings_are_not_all_booked_at_the_same_time(data):
    booked_at = {
        meeting["created_at"]
        for meeting in data["meetings"]
        if meeting["scheduled_range"].lower > MEETING_STATUS_CUTOFF
    }
    assert len(booked_at) > 1


# Invalid arguments


@pytest.mark.parametrize(
    "kwargs",
    [
        {"organizations": 0},
        {"advisors_per_org": 0},
        {"clients_per_advisor": -1},
        {"goals_per_client": (2, 1)},
        {"goals_per_client": (-1, 1)},
        {"goals_per_client": (0, len(GOAL_TEMPLATES) + 1)},
        {"notes_per_client": (2, 1)},
        {"notes_per_client": (0, len(NOTE_TEMPLATES) + 1)},
        {"meetings_per_client": (-1, 1)},
        {"meetings_per_client": (0, MAX_MEETINGS_PER_CLIENT + 1)},
    ],
)
def test_invalid_arguments_raise_value_error(kwargs):
    with pytest.raises(ValueError):
        generate(SEED, **kwargs)
