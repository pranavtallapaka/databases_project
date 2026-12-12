# Stage 3 — SQL injection, indexes, transactions, and AI usage

This file covers the four Stage 3 rubric items and says exactly where each one lives in the code.
Each concept also has a demo script you can run on camera (`server/demo_*.py`).

> **After pulling these changes, reload the database once.** `sightings` has a new `version`
> column, so run `mysql -u root -p < db/schema.sql` and then `mysql -u root -p wildlife_tracker < db/seed.sql`.

---

## 1. SQL injection protection 

**Method: parameterized queries through SQLAlchemy, plus input validation.**

1. **Parameterized queries.** No SQL string in the app is ever built by pasting user input into it.
   Every query is built with SQLAlchemy expressions, such as `Sighting.park_id == park_id`.
   SQLAlchemy turns each one into SQL with a placeholder (`WHERE sightings.park_id = %(park_id_1)s`)
   and hands the user's value to the MySQL driver **separately**. The driver (PyMySQL) escapes the
   value before the query is sent. The value can only ever be compared as data and can never become
   part of the SQL command.
   - *Accuracy note:* PyMySQL does this escaping on the client side. It does not use MySQL's
     server-side `PREPARE` statement. Both are parameterized queries, and both stop injection,
     because the SQL text and the values never get mixed together by the app.
2. **Input validation and type conversion.** Before any value reaches a query, it is converted to the
   type it should be. `to_int()` and `to_date()` in `app.py` return `None` for anything that isn't a
   real number or date, and `validate_sighting()` rejects the request with HTTP 400. So a
   `species_id` of `"1 OR 1=1"` never reaches the database at all.
3. **Database constraints as a last line.** Foreign keys, CHECKs and ENUMs in `schema.sql` reject
   bad values even if a bug got past the app.

**Code to show:**
- `report_filters()` in `server/app.py`: the report filters, the place users type free values.
- `validate_sighting()`, `to_int()` and `to_date()` in `server/app.py`.
- `server/demo_sql_injection.py`: prints the real SQL template with its placeholder, sends
  `' OR 1=1 -- ` to the report (0 rows, not all rows), sends `"1 OR 1=1"` as an ID (rejected),
  and saves a note containing `DROP TABLE` (stored as plain text, the table is fine).
- For a live view, start Flask with `SQL_ECHO=1 python app.py`. Every statement is printed with
  its parameters listed separately.

---

## 2. Indexes 

MySQL automatically indexes every PRIMARY KEY and UNIQUE column. The indexes below are the ones
I added, plus the automatic ones the app relies on. "Verified" means `server/demo_indexes.py`
showed MySQL choosing that index in `EXPLAIN` with 50,000 sightings loaded.

| Index | Columns | Query it supports | Where it's used in the app | Verified |
|---|---|---|---|---|
| `idx_sightings_date` | `sightings(sighting_date)` | `WHERE sighting_date BETWEEN ? AND ?` and `ORDER BY sighting_date DESC` | **Sightings Report** with a from/to date; **Manage Sightings** table (newest first) | yes |
| `idx_sightings_park_date` | `sightings(park_id, sighting_date)` | `WHERE park_id = ? AND sighting_date BETWEEN ? AND ?` | **Sightings Report** with the Park dropdown (+ optional dates) | yes |
| `idx_sightings_species_date` | `sightings(species_id, sighting_date)` | `WHERE species_id = ?` (+ dates); also the join from species → sightings | **Sightings Report** with the Species dropdown, and the second step of the Status filter | yes |
| `idx_species_status` | `species(status_code)` | `WHERE species.status_code = ?` | **Sightings Report** with the Conservation status dropdown | yes |
| PRIMARY KEY of `sighting_observers` | `(sighting_id, observer_id)` | `WHERE sighting_id = ?` / `IN (...)` | "Observers" count column and "Avg observers" statistic in the **report**; observer names in the **Manage** table; replacing observers on **edit** | yes |
| `idx_so_observer` | `sighting_observers(observer_id)` | `WHERE observer_id = ?` | The foreign-key check when an observer is deleted (InnoDB needs an index here) | n/a |
| `idx_observers_name` | `observers(name)` | `ORDER BY name` | Observer checkboxes on the **Add/Edit** form | not at this size* |
| UNIQUE on `parks.name`, `species.common_name`, `conservation_statuses.severity` | | `ORDER BY name` / `ORDER BY severity` | Park, species and status **dropdowns** | not at this size* |

**Why composite indexes (park, date) and (species, date)?** The report almost always combines a
park or species with a date range. With the equality column first and the date second, MySQL can
jump to one park's rows and then read only the dates in range. These indexes also act as the
indexes for the `park_id` and `species_id` foreign keys, so no extra index was needed for those.

**\*Why the dropdown indexes aren't used right now.** The lookup tables have only 5–9 rows. For a
table that small, MySQL's optimizer correctly decides that reading the whole table and sorting it is
cheaper than going through an index, so `EXPLAIN` shows `key = NULL, Using filesort`. The indexes
are there for when these tables grow. With hundreds of observers, `ORDER BY name` can read the
index in order instead of sorting every time the form opens.

**Why no index on `animal_count`?** The min/max animal filter is always a secondary filter on top of
date, park or species, which are much more selective. An index on it would rarely be chosen and
would slow down every insert and update.

**Demo:** `python demo_indexes.py --bulk 50000`, then `python demo_indexes.py`, then
`python demo_indexes.py --cleanup`. The `key` column of each EXPLAIN shows the index used.
(The plans in this file came from MariaDB. MySQL 8 on your Mac may differ in small ways, so use
what your own run prints.)

---

## 3. Transactions, concurrent access, and isolation level

**Isolation level: `REPEATABLE READ`**, set for every connection in `app.py`:
`app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"isolation_level": "REPEATABLE READ"}`.

### Transactions in the app
| Operation | What's inside one transaction | Code |
|---|---|---|
| Add a sighting | INSERT into `sightings` + one INSERT per observer into `sighting_observers` | `create_sighting()` |
| Edit a sighting | Lock the row, check the version, UPDATE `sightings`, DELETE/INSERT `sighting_observers` rows, bump the version | `update_sighting()`, `lock_sighting()` |
| Delete a sighting | Lock the row, check the version, DELETE (the links go with it via ON DELETE CASCADE) | `delete_sighting()` |
| Run the report | The 4 SELECTs (rows, statistics, observer links, per-species breakdown) | `report()` |

Each write either fully commits (`db.session.commit()`) or fully rolls back (`db.session.rollback()`),
so a sighting can never end up saved without its observers, or the other way round.

### The concurrency problems and how each one is handled
1. **Two users save the same sighting at the same moment.** `lock_sighting()` runs
   `SELECT ... FOR UPDATE`, which puts an exclusive lock on that row. The second user's
   transaction waits until the first commits, so their saves happen one after the other and never
   interleave.
2. **Lost update: B saves a form they opened before A's save.** The lock alone doesn't catch this,
   because B's request arrives after A is completely finished. So every sighting has a `version`
   number. The form sends back the version it was loaded at. If it no longer matches the database,
   the server rolls back and returns **HTTP 409**, and the page reloads the latest copy so B can
   review it and save again. Without this, B would silently overwrite A's change.
3. **A report runs while someone is adding sightings.** The report runs four separate queries.
   Under REPEATABLE READ, all four read from **one snapshot** taken at the first query, so the
   totals always match the rows shown. Under READ COMMITTED, a sighting committed between query 1
   and query 2 would appear in one but not the other.
4. **Deadlocks.** If MySQL ever has to break a deadlock between two transactions, it rolls one back.
   `handle_lock_error()` catches that, rolls back cleanly, and returns HTTP 503 ("please try again")
   instead of crashing.

### Why REPEATABLE READ and not the others
- **READ UNCOMMITTED:** reports could show sightings another user is still typing and later cancels
  (dirty reads). Not acceptable.
- **READ COMMITTED:** no dirty reads, but each query sees a fresh view. The report's rows and its
  statistics could disagree. `demo_concurrency.py` shows this happening.
- **REPEATABLE READ (chosen):** one consistent snapshot per transaction, which is exactly what a
  multi-query report needs. Combined with `FOR UPDATE` and the version check on writes, it also
  prevents lost updates. It's also MySQL's default, so nothing unusual is happening.
- **SERIALIZABLE:** MySQL implements it by turning every plain SELECT into a locking read. Every
  report would then block anyone trying to add or edit a sighting, and the risk of deadlocks goes
  up, for no benefit this app needs.

**Demo:** `python demo_concurrency.py` (no server needed). It shows:
(1) B's stale save rejected with 409 while A's change survives,
(2) B's save waiting about 3 seconds for A's `FOR UPDATE` lock, then succeeding, and
(3) the same two-query report at REPEATABLE READ (counts match) vs READ COMMITTED (counts differ).

---

## AI Usage

**Tools used:** Claude (Anthropic), used through the Claude app.

**What AI assisted with**
- Drafting the initial database schema (tables, keys, constraints, indexes) and the sample data in `seed.sql`.
- Generating a first version of the Flask + SQLAlchemy backend (`app.py`, `models.py`) and the React frontend components.
- Stage 3 features: the row locking (`SELECT ... FOR UPDATE`), the version-number check for concurrent edits, the explicit REPEATABLE READ isolation level, and the three demo scripts (`demo_sql_injection.py`, `demo_indexes.py`, `demo_concurrency.py`).
- Explaining error messages and setup steps (installing MySQL with Homebrew, running the project in PyCharm).
- Drafting the database design write-up and this project's documentation.

**What I decided and did myself**
- Chose the stack: Python, Flask, SQLAlchemy and React with MySQL. The first draft used Node/Express, and I had it switched to Flask.
- Set up MySQL, the virtual environment and the project on my own machine, and ran every part of the app myself.
- Debugged a connection failure: the app crashed because my MySQL password contained an `@`, which broke the connection URL. I traced it using the error output, and the fix was to build the URL with SQLAlchemy's `URL.create()`, which escapes special characters.
- Chose which filters the report has: date range, park, species, conservation status, and a min/max animal count range.

**How I verified the AI-generated output**
- Tested every feature through the UI: adding, editing and deleting sightings, every report filter, and the before/after report numbers.
- Ran all three demo scripts against my own MySQL database and checked the results directly in MySQL (e.g. `SELECT * FROM sighting_observers`).
- Tested concurrent edits with two browser tabs to confirm a stale save is rejected.
- Checked the concurrency, locking and index design against the official documentation:
  - MySQL 8.0 Reference Manual, "Transaction Isolation Levels": confirmed REPEATABLE READ gives each transaction a consistent snapshot, and that InnoDB's SERIALIZABLE turns plain SELECTs into locking reads. https://dev.mysql.com/doc/refman/8.0/en/innodb-transaction-isolation-levels.html
  - MySQL 8.0 Reference Manual, "Locking Reads": confirmed `SELECT ... FOR UPDATE` locks the row until the transaction commits or rolls back. https://dev.mysql.com/doc/refman/8.0/en/innodb-locking-reads.html
  - MySQL 8.0 Reference Manual, "How MySQL Uses Indexes": confirmed why MySQL may skip an index and scan the table when the table is small. https://dev.mysql.com/doc/refman/8.0/en/mysql-indexes.html
  - SQLAlchemy 2.0 docs, `Select.with_for_update()`: confirmed it generates `SELECT ... FOR UPDATE` on MySQL. https://docs.sqlalchemy.org/en/20/core/selectable.html#sqlalchemy.sql.expression.Select.with_for_update
- Read through all of the code so I can explain each part, including the transaction flow, the indexes and the injection protections.

---

## Changes since Stage 2
- Added a `version` column to `sightings` (optimistic concurrency).
- Edits and deletes now lock the row with `SELECT ... FOR UPDATE` and check the version (409 on conflict).
- The isolation level is now set explicitly (REPEATABLE READ) instead of left to the default.
- Added deadlock handling (503 instead of a crash).
- Added three demo scripts: `demo_sql_injection.py`, `demo_indexes.py` and `demo_concurrency.py`.
- Known limitation: there are no user accounts, so "two users" in the demos means two browser tabs
  or two simulated clients.
