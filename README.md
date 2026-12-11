# Wildlife Sightings Tracker — CS348 Project

> **Stage 3:** SQL injection protection, indexes, transactions/isolation levels and AI usage are
> documented in **[STAGE3.md](STAGE3.md)**, with runnable demo scripts in `server/demo_*.py`.

Rangers, researchers and volunteers record wildlife sightings in protected parks.
The app lets a user **add / edit / delete sightings** (Requirement 1) and run a
**filtered sightings report with statistics** (Requirement 2).

**Stack:** MySQL 8 · Python + Flask + SQLAlchemy (PyMySQL driver) · React 18 (Vite)

```
wildlife-tracker/
├── db/
│   ├── schema.sql        # tables, keys, constraints, indexes (source of truth)
│   └── seed.sql          # sample data
├── server/               # Flask REST API
│   ├── app.py            # all routes (CRUD + report + lookups)
│   ├── models.py         # SQLAlchemy ORM models mirroring schema.sql
│   ├── requirements.txt
│   ├── .env.example
│   ├── demo_sql_injection.py   # Stage 3 (a) demo
│   ├── demo_indexes.py         # Stage 3 (b) demo: EXPLAIN every important query
│   └── demo_concurrency.py     # Stage 3 (c) demo: locks, lost updates, isolation levels
└── client/               # React front end
    └── src/
        ├── App.jsx                     # tabs + loads lookup data from DB
        ├── api.js                      # fetch wrapper
        └── components/
            ├── SightingsPage.jsx       # Requirement 1 (table + edit/delete)
            ├── SightingForm.jsx        # Requirement 1 (add/edit form)
            └── ReportPage.jsx          # Requirement 2 (filters + report)
```

---

## Setup

Prerequisites: **Python 3.10+**, **Node.js 18+** (only to run React), and **MySQL 8** (MariaDB 10.6+ also works).

```bash
# 1. Create the database and load sample data
mysql -u root -p < db/schema.sql
mysql -u root -p wildlife_tracker < db/seed.sql

# 2. Start the Flask API (http://127.0.0.1:5001)
cd server
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then put your MySQL password in .env
python app.py

# 3. In a second terminal, start React (http://localhost:5173)
cd client
npm install
npm run dev
```

Open http://localhost:5173. Vite forwards every `/api/*` request to Flask on port 5001.
(Port 5001 is used because macOS reserves port 5000 for AirPlay.)

To reset the data before recording the demo, run the two `mysql` commands again.
Setting `SQLALCHEMY_ECHO = True` in `app.py` prints every SQL statement SQLAlchemy runs to the Flask terminal, which helps when you're explaining the code in the demo.

### In PyCharm

1. **File → Open** and choose the `wildlife-tracker` folder.
2. **Settings → Project → Python Interpreter → Add Interpreter → Virtualenv**, with the location set to `server/.venv`. Then open `server/requirements.txt` and click "Install requirements" when PyCharm offers it.
3. Right-click `server/app.py` → **Run 'app'**. Set the run configuration's working directory to `server` so it finds `.env`.
4. In PyCharm's **Terminal** tab, run `cd client`, then `npm install`, then `npm run dev`.

---

## 1. Database design (Stage 2 deliverable)

| Table | Columns | Primary key | Foreign keys |
|---|---|---|---|
| **parks** | park_id, name (UNIQUE), region, area_km2 | park_id | — |
| **conservation_statuses** | status_code, label (UNIQUE), severity (UNIQUE) | status_code | — |
| **species** | species_id, common_name (UNIQUE), scientific_name (UNIQUE), status_code | species_id | status_code → conservation_statuses |
| **observers** | observer_id, name, email (UNIQUE), role | observer_id | — |
| **sightings** *(main table)* | sighting_id, species_id, park_id, sighting_date, animal_count, behavior, notes, created_at, updated_at | sighting_id | species_id → species, park_id → parks |
| **sighting_observers** *(junction)* | sighting_id, observer_id | (sighting_id, observer_id) | sighting_id → sightings **ON DELETE CASCADE**, observer_id → observers |

Relationships:
- One **species** has many **sightings**. One **park** has many **sightings**.
- **sightings** ↔ **observers** is many-to-many through **sighting_observers**. This works like `MeetingOrganizers` in the course's sample app.
- One **conservation status** has many **species**.

Design choices:
- `CHECK (animal_count BETWEEN 1 AND 10000)` and an `ENUM` for behavior keep bad data out at the DB level.
- `ON DELETE RESTRICT` on species/parks/observers stops you deleting a lookup row that sightings still use.
- `ON DELETE CASCADE` on the junction table means deleting a sighting also removes its observer links.
- Conservation status is its own table, not an ENUM. That lets the report's status dropdown come from the DB, and `severity` gives a meaningful sort order.
- The tables are created by `schema.sql`, not by SQLAlchemy's `create_all()`. That keeps all the keys, CHECKs and indexes in one SQL file, and `models.py` only mirrors it.

Indexes are already in `schema.sql` (needed for Stage 3): `sighting_date`, `(park_id, sighting_date)`, `(species_id, sighting_date)`, `species(status_code)`, `sighting_observers(observer_id)` and `observers(name)`.

---

## 2. Requirement 1 — Insert / update / delete (`sightings` + `sighting_observers`)

| Action | UI | API | What happens in the DB |
|---|---|---|---|
| Insert | "Add a sighting" form | `POST /api/sightings` | `INSERT INTO sightings`, then one `INSERT INTO sighting_observers` per checked observer, **in one transaction** |
| Update | "Edit" button fills the form | `PUT /api/sightings/<id>` | `UPDATE sightings`, then DELETE the removed and INSERT the added `sighting_observers` rows, **in one transaction** |
| Delete | "Delete" button | `DELETE /api/sightings/<id>` | `DELETE FROM sightings` (its junction rows are removed too) |

Code to point at:
- `create_sighting`, `update_sighting`, `delete_sighting` and `apply_sighting` in `server/app.py`
- the `observers` relationship in `server/models.py`
- `client/src/components/SightingForm.jsx` and `SightingsPage.jsx`

When `sighting.observers` is replaced with a new list, SQLAlchemy works out which `sighting_observers` rows to delete and insert. Everything is written in one transaction at `db.session.commit()`. If something goes wrong, `db.session.rollback()` undoes all of it.

## 3. Requirement 2 — Filtered report

Filters (all optional): **date range**, **park**, **species**, **conservation status**, and a **min/max animal count range**.

The report shows:
- Summary stats: total sightings, total animals, average group size, largest group, distinct species, distinct parks, and average observers per sighting.
- A per-species breakdown.
- The list of matching sightings.

`GET /api/report?startDate=&endDate=&parkId=&speciesId=&status=&minCount=&maxCount=`

`report_filters()` in `server/app.py` adds one `.where()` condition for each filter the user filled in. SQLAlchemy sends the values as bound parameters, never as part of the SQL string, so they can't be run as SQL.

## 4. UI built from database data (point c)

`App.jsx` calls `GET /api/lookups` once when the page loads. The `lookups()` route in `app.py` runs:

```python
select(Park).order_by(Park.name)
select(Species).options(joinedload(Species.status)).order_by(Species.common_name)
select(Observer).order_by(Observer.name)
select(ConservationStatus).order_by(ConservationStatus.severity.desc())
```

The results fill the **Species / Park dropdowns** and the **Observer checkboxes** in the form. They also fill the **Park / Species / Status dropdowns** in the report. Nothing is hard-coded. To show this in the demo:

```sql
INSERT INTO parks (name, region, area_km2) VALUES ('Masai Mara', 'Kenya', 1510);
```

Refresh the page and the new park appears in both dropdowns.

---

## Suggested demo script (≈ 8–10 min)

1. **DB design (1 min):** open `schema.sql` and go through the tables, PKs and FKs, and the cascade/restrict choices. Show that `models.py` mirrors them.
2. **Point c (1.5 min):** show the `lookups()` route in `app.py` and the `.map()` that builds `<option>`s in `SightingForm.jsx`. Run the `INSERT INTO parks` above in MySQL, refresh, and show the new park in the dropdown.
3. **Report BEFORE (1 min):** go to the Report tab, pick **Serengeti National Park**, and click Run. Note the stats (4 sightings, 170 animals, avg 42.5).
4. **Requirement 1 (3 min):**
   - **Insert:** add a Lion sighting in Serengeti, 9 animals, 2 observers. Show the new row, then run `SELECT * FROM sighting_observers WHERE sighting_id = …` in MySQL.
   - **Update:** edit it to 12 animals and change the observers. Show the junction rows changed.
   - **Delete:** delete another Serengeti sighting and show its junction rows are gone.
   - Walk through `create_sighting` / `update_sighting` / `delete_sighting` and the commit/rollback code.
5. **Report AFTER (1.5 min):** run the same Serengeti filter and show the stats changed. Then show a range filter, e.g. dates 2026‑07‑01 → 2026‑08‑31 and animals 2–50. Walk through `report_filters()` and the stats query in `report()`.

---

## AI Usage

See the **AI usage** section of [STAGE3.md](STAGE3.md).
