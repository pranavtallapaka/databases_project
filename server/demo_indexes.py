"""Stage 3 demo (b): which index each important query uses.

Run from the server/ folder with the venv active:

    python demo_indexes.py --bulk 50000   # add 50,000 fake sightings (realistic size)
    python demo_indexes.py                # EXPLAIN every important query
    python demo_indexes.py --cleanup      # remove the fake sightings again

With only the 16 sample rows MySQL often just scans the whole table, because
that is cheaper than using an index on a tiny table. Load the bulk data first
so the EXPLAIN output shows what happens at a realistic size.

Each query below is built exactly the way app.py builds it, then run with
EXPLAIN in front so MySQL shows its plan (the "key" column = index used).
"""
import random
import sys
from datetime import date, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import joinedload

from app import app, report_filters, with_report_joins
from models import (ConservationStatus, Observer, Park, Sighting, Species, db,
                    sighting_observers)

BULK_NOTE = "bulk-demo"


def bulk_insert(n):
    rng = random.Random(348)
    species = db.session.scalars(select(Species.species_id)).all()
    parks = db.session.scalars(select(Park.park_id)).all()
    observers = db.session.scalars(select(Observer.observer_id)).all()
    start = date(2020, 1, 1)
    with db.engine.begin() as conn:
        rows = [{"s": rng.choice(species), "p": rng.choice(parks),
                 "d": start + timedelta(days=rng.randrange(2500)),
                 "c": rng.randint(1, 200), "n": BULK_NOTE} for _ in range(n)]
        conn.execute(text("INSERT INTO sightings (species_id, park_id, sighting_date, animal_count, notes) "
                          "VALUES (:s, :p, :d, :c, :n)"), rows)
        ids = conn.execute(text("SELECT sighting_id FROM sightings WHERE notes = :n"), {"n": BULK_NOTE}).scalars().all()
        links = [{"s": i, "o": o} for i in ids for o in rng.sample(observers, rng.randint(1, 2))]
        conn.execute(text("INSERT INTO sighting_observers (sighting_id, observer_id) VALUES (:s, :o)"), links)
        for t in ("sightings", "sighting_observers", "species", "parks", "observers"):
            conn.execute(text(f"ANALYZE TABLE {t}"))  # refresh the optimizer's statistics
    print(f"Inserted {n} sightings and {len(links)} observer links.")


def cleanup():
    with db.engine.begin() as conn:
        n = conn.execute(text("DELETE FROM sightings WHERE notes = :n"), {"n": BULK_NOTE}).rowcount
        conn.execute(text("ANALYZE TABLE sightings"))
    print(f"Removed {n} bulk sightings (their observer links were removed by ON DELETE CASCADE).")


def explain(title, used_by, stmt):
    compiled = stmt.compile(dialect=db.engine.dialect, compile_kwargs={"render_postcompile": True})
    sql = str(compiled)
    with db.engine.connect() as conn:
        plan = conn.exec_driver_sql("EXPLAIN " + sql, compiled.params).mappings().all()
    print("\n" + "-" * 78)
    print(f"{title}\n  Used by: {used_by}")
    print("  SQL: " + " ".join(sql.split())[:240] + (" ..." if len(sql) > 240 else ""))
    for row in plan:
        print(f"    table={row['table']!s:<22} type={row['type']!s:<7} key={row['key']!s:<28} "
              f"rows={row['rows']!s:<7} extra={row['Extra']}")


def run_explains():
    # Same correlated subquery the report uses
    observer_count = (select(func.count())
                      .where(sighting_observers.c.sighting_id == Sighting.sighting_id)
                      .scalar_subquery())

    def report_rows(filters):
        return with_report_joins(select(
            Sighting.sighting_id, Sighting.sighting_date, Species.common_name,
            ConservationStatus.label, Park.name, Sighting.animal_count,
            Sighting.behavior, observer_count.label("observer_count"),
        )).where(*report_filters(filters)).order_by(Sighting.sighting_date, Sighting.sighting_id)

    explain("Report filtered by DATE RANGE", "Sightings Report (from/to date)  -> idx_sightings_date",
            report_rows({"startDate": "2026-07-01", "endDate": "2026-08-31"}))
    explain("Report filtered by PARK + date range", "Sightings Report (park dropdown)  -> idx_sightings_park_date",
            report_rows({"parkId": "1", "startDate": "2025-01-01", "endDate": "2025-12-31"}))
    explain("Report filtered by SPECIES", "Sightings Report (species dropdown)  -> idx_sightings_species_date",
            report_rows({"speciesId": "3"}))
    explain("Report filtered by CONSERVATION STATUS", "Sightings Report (status dropdown)  -> idx_species_status, "
            "then idx_sightings_species_date", report_rows({"status": "CR"}))
    explain("Report statistics, observers per sighting", "Report stats  -> PRIMARY key of sighting_observers",
            with_report_joins(select(func.count()).select_from(sighting_observers)
                              .join(Sighting, Sighting.sighting_id == sighting_observers.c.sighting_id))
            .where(*report_filters({"startDate": "2026-07-01", "endDate": "2026-08-31"})))
    explain("All sightings, newest first", "Manage Sightings table  -> idx_sightings_date",
            select(Sighting).order_by(Sighting.sighting_date.desc(), Sighting.sighting_id.desc()).limit(50))
    explain("Load observers for a page of sightings", "Manage Sightings table (observer names)  -> PRIMARY of sighting_observers",
            select(Observer).join(sighting_observers).where(sighting_observers.c.sighting_id.in_([1, 2, 3])))
    explain("Park dropdown", "Add/Edit form + report filter  -> UNIQUE index on parks.name",
            select(Park).order_by(Park.name))
    explain("Species dropdown", "Add/Edit form + report filter  -> UNIQUE index on species.common_name",
            select(Species).options(joinedload(Species.status)).order_by(Species.common_name))
    explain("Observer checkboxes", "Add/Edit form  -> idx_observers_name",
            select(Observer).order_by(Observer.name))
    explain("Conservation status dropdown", "Report filter  -> UNIQUE index on severity",
            select(ConservationStatus).order_by(ConservationStatus.severity.desc()))


with app.app_context():
    if "--bulk" in sys.argv:
        bulk_insert(int(sys.argv[sys.argv.index("--bulk") + 1]))
    elif "--cleanup" in sys.argv:
        cleanup()
    else:
        total = db.session.scalar(select(func.count()).select_from(Sighting))
        print(f"sightings table has {total} rows"
              + ("" if total > 1000 else "  (tiny table: run with --bulk 50000 first for realistic plans)"))
        run_explains()
