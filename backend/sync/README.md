# Laptop ↔ cloud sync

Aircrop runs in two places with the same code:

| Node | `SYNC_ROLE` | Database | Node id |
|---|---|---|---|
| Cloud | `hub` (default) | Postgres | `hub` |
| Desktop app on a laptop | `edge` | SQLite | a UUID chosen on first start |

Laptops work fully offline and sync with the hub whenever they have a
connection. The hub is the meeting point: laptops never talk to each other.

## How a change travels

```
laptop: repository write ──► Change row (origin = laptop) ──► push ──► hub applies it
                                                                     ──► Change row (origin = laptop)
other laptop ◄── apply ◄── pull (since=<cursor>) ◄───────────────────────┘
```

1. Every write through a repository (`core/repository.py`) appends a `Change`
   with only the fields it wrote, in the same transaction (`recorder.py`).
2. The laptop's agent (`client.py`) pushes its own changes in batches of 200
   and moves its `pushed_seq` cursor only after the hub answers.
3. It then pulls everything newer than its `pulled_seq` cursor that its user
   may see (`visibility.py`), except changes it made itself.
4. The same applier (`apply.py`) runs on both sides.

## Conflicts

**Field-level last-writer-wins**, with hybrid logical clock timestamps
(`hlc.py`). The HLC follows wall-clock time, never goes backwards, and keeps
order across machines even when a laptop clock is wrong.

* Two people edit different fields of the same record: both edits are kept.
* Two people edit the same field: the later one wins on every node. The
  losing value is stored in `Conflict`, so a review screen can show it.
* A delete wins over concurrent edits (tombstone in `RecordClock`).
* A timestamp more than 24 h in the future is refused.

## What syncs

Defined in `registry.py`. One `Entity` per table; the rest is generic.

| Entity | Direction | Notes |
|---|---|---|
| user | cloud → laptop | never passwords; accounts are managed in the cloud |
| land | both | |
| analysis, analysis_image | both | results first; image bytes later (see below) |
| orthomosaic | cloud → laptop | processing happens in the cloud |
| flight_mission | both | operators may log flights on any field |

Permissions on push mirror the API: agronomists write their own fields and
their reports, operators log flights, farmers write nothing.

## Robustness

* Retrying a push is safe: a change is recognised by its id (`duplicate`).
* Each change is applied in its own transaction: one bad change is
  `rejected` without blocking the rest of the batch.
* With no network, `run_once()` records the error and returns. Local work
  carries on, and the status endpoint shows what is waiting.
* Pulls hold back the last `SYNC_PULL_LAG_SECONDS` (5 s) of changes, so a
  transaction still committing can't be skipped by a cursor.

## Commands

```bash
# Cloud, after migrate (Compose and k8s run it automatically):
python manage.py sync_backfill        # log rows that predate sync; safe to re-run

# Laptop (SYNC_ROLE=edge):
python manage.py sync_register https://app.example.com agro
python manage.py sync_run --loop --interval 30
```

## Endpoints

| | |
|---|---|
| `POST /api/sync/devices/` | register a laptop (user login), returns its token once |
| `GET /api/sync/devices/` | my devices (admin: all) |
| `POST /api/sync/devices/<id>/revoke/` | lost or retired laptop |
| `POST /api/sync/push/` | `Authorization: Device <token>`, at most 500 changes |
| `GET /api/sync/pull/?since=&limit=` | same auth, at most 1000 changes per page |
| `GET /api/sync/status/` | role, node; on a laptop: pending changes, last sync, last error, conflicts |

## Not yet

* **File bytes** (photos, annotated images, PDFs). Records already carry
  file names; the next step uploads files with content hashes and resumable
  chunks, results first and full-size originals in the background.
* **Export/import by file** for teams with no connection at all.
* **Offline login** on the laptop (needs the user's password hash or a
  long-lived offline session).
* **Visibility changes:** when a user gains access to an existing field
  (e.g. a farmer moves to another agronomist), its history before that moment
  only reaches their laptop through a full re-sync (`pulled_seq` = 0).
