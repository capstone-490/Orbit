<!-- Above 50% AI-generated -->
# Conflict Dataset: Label Definitions

**Status:** Will review in January 2027.
**Dataset:** `backend/tests/fixtures/conflict_dataset/v1.json`

## Background

Orbit's AI agents never change anything directly: they propose changes, and
the advisor accepts or rejects them (see the `agents` and `approval_requests`
tables). The reconciliation engine checks proposals before the advisor sees
them. This dataset is the answer key for testing it.

## What a case is

Each case compares two sides. `side_a` is the currently stored record or
agent A's proposal. `side_b` is always agent B's proposal.

| Field | Meaning |
|---|---|
| `proposal_id` | Unique id for the proposal, e.g. `P-001` |
| `source` | The agent's name (e.g. `follow_up_agent`), or `stored` |
| `target_type` | `client`, `goal`, `note` or `meeting` |
| `target_id` | The item being changed, or `null` when creating a new one |
| `client_id` | The client the change belongs to |
| `action` | `create`, `update`, `reschedule` or `cancel` |
| `changes` | The fields and values being proposed |
| `based_on_updated_at` | The target's `updated_at` when the agent read it (`null` for `create`) |
| `proposed_at` | When the agent made the proposal |
| `depends_on` | `null`, or `{"proposal_id": ..., "status": "rejected"}` when built on another proposal |

A stored side has only `source`, `target_type`, `target_id`, `client_id`,
`values` (current values) and `updated_at`.

When both sides are proposals, both are assumed to be based on the current
version of the target unless `depends_on` says otherwise.

## Decision order

Check in this order and use the first label that matches, so every case gets
exactly one label:

1. `stale`
2. `duplicate`
3. `conflict`
4. `no_conflict`

## Normalization

Free-text fields (`title`, `name`, `content`, `cancellation_reason`) are
compared after trimming spaces, collapsing repeated spaces and ignoring case,
so `"Grow RRSP savings"` and `"grow rrsp savings "` are equal. All other
fields (dates, times, onboarding stages, statuses) are compared exactly.

## Labels

### 1. `stale`

A proposal is based on information that is **outdated or was never
approved**: either the target changed after the agent read it
(`based_on_updated_at` is earlier than the stored `updated_at`), or it
`depends_on` another proposal that was rejected. Accepting one
proposal can therefore make other pending proposals stale.

**Engine should:** mark it as outdated and ask the agent to re-run.

**Example:** On December 5, an agent read Jordan's record while Jordan was at
the "Investment education" stage and proposed moving Jordan to "Tax
education". On December 6, the advisor had already moved Jordan to "Financial
plan", so the proposal would move Jordan backwards.

### 2. `duplicate`

Two proposals make **the same change**, from the same agent or different
agents: same `target_type`, `target_id`, `client_id` and `action`, and equal
`changes` after normalization. Only exact matches count.

**Engine should:** combine them into one request.

**Example:** The follow-up agent runs every morning. On Monday it proposed a
follow-up meeting with Jordan for Friday. The advisor hadn't approved it by
Tuesday, so the agent proposed the same meeting again.

### 3. `conflict`

Two proposals target **the same item** and **can't both be applied**: they
set the same field to different values, or their actions contradict each
other (e.g. `reschedule` vs. `cancel`).

**Engine should:** show both options for the advisor to choose.

**Example:** The follow-up agent proposes rescheduling Avery's meeting to
next week because Avery asked to push it back, while the pre-meeting agent
proposes cancelling it because Avery hasn't sent the required documents.

### 4. `no_conflict`

The proposals **change different things** (different items, or different
fields of the same item), so both can go ahead.

**Engine should:** show both as normal for the advisor to accept or reject.

**Example:** One agent adds a meeting summary note for Jordan, and another
proposes the goal "Build a 6-month emergency fund" for Jordan.

## Data safety

All cases are built from the synthetic data generator (seed 42). No
real client data is used.