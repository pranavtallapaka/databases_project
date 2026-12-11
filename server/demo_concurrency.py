"""Stage 3 demo (c): transactions, concurrent access, and isolation levels.

Run from the server/ folder with the venv active:
    python demo_concurrency.py

Simulates two users ("A" and "B") working on the same data at the same time.
It does NOT need the Flask server running, and it puts the data back the way
it found it (only the sightings' version numbers go up).
"""
import threading
import time

from sqlalchemy import func, select, text

from app import app
from models import Sighting, db

SERENGETI = 1


def line(title):
    print("\n" + "=" * 70 + f"\n{title}\n" + "=" * 70)


def edit_body(s, **changes):
    """Turn a sighting (as the API returns it) into a PUT body."""
    body = {k: s[k] for k in ("species_id", "park_id", "sighting_date", "animal_count",
                              "behavior", "notes", "observer_ids", "version")}
    body.update(changes)
    return body


with app.app_context():
    client = app.test_client()
    print("Isolation level used by the app's connections:",
          db.engine.connect().get_isolation_level())

    # -----------------------------------------------------------------
    line("1) Lost update: A and B open the same sighting, both press Save")
    # -----------------------------------------------------------------
    sid = db.session.scalar(select(Sighting.sighting_id).order_by(Sighting.sighting_id.desc()))
    a_view = client.get(f"/api/sightings/{sid}").get_json()
    b_view = client.get(f"/api/sightings/{sid}").get_json()
    print(f"  Both load sighting #{sid} at version {a_view['version']}, count = {a_view['animal_count']}")

    r = client.put(f"/api/sightings/{sid}", json=edit_body(a_view, animal_count=a_view["animal_count"] + 1))
    print(f"  A saves count+1          -> HTTP {r.status_code} {r.get_json()}")
    r = client.put(f"/api/sightings/{sid}", json=edit_body(b_view, animal_count=99))
    print(f"  B saves count=99 (stale) -> HTTP {r.status_code}")
    print(f"     {r.get_json()['error']}")
    now = client.get(f"/api/sightings/{sid}").get_json()
    print(f"  Database still has A's value: count = {now['animal_count']}, version = {now['version']}")
    client.put(f"/api/sightings/{sid}", json=edit_body(now, animal_count=a_view["animal_count"]))
    print("  (count put back to its original value)")

    # -----------------------------------------------------------------
    line("2) Row lock: A is in the middle of saving, B tries to save the same row")
    # -----------------------------------------------------------------
    current = client.get(f"/api/sightings/{sid}").get_json()
    conn_a = db.engine.connect()
    tx_a = conn_a.begin()
    conn_a.execute(text("SELECT * FROM sightings WHERE sighting_id = :id FOR UPDATE"), {"id": sid})
    print(f"  A: SELECT ... FOR UPDATE on sighting #{sid}  (lock held, transaction still open)")

    result = {}

    def user_b():
        with app.app_context():
            t0 = time.time()
            res = app.test_client().put(f"/api/sightings/{sid}", json=edit_body(current))
            result.update(status=res.status_code, waited=time.time() - t0)

    t = threading.Thread(target=user_b)
    t.start()
    time.sleep(3)
    print("  B: PUT /api/sightings/... started 3 s ago and is still waiting for A's lock...")
    tx_a.commit()
    conn_a.close()
    print("  A: COMMIT (lock released)")
    t.join()
    print(f"  B: finished with HTTP {result['status']} after waiting {result['waited']:.1f} s")

    # -----------------------------------------------------------------
    line("3) Why REPEATABLE READ: the report needs one consistent snapshot")
    # -----------------------------------------------------------------
    count_sql = text("SELECT COUNT(*) FROM sightings WHERE park_id = :p")
    insert_sql = text("INSERT INTO sightings (species_id, park_id, sighting_date, animal_count) "
                      "VALUES (2, :p, '2026-12-01', 4)")
    demo_ids = []

    for level in ("REPEATABLE READ", "READ COMMITTED"):
        print(f"\n  --- A runs the report at {level} ---")
        conn_a = db.engine.connect().execution_options(isolation_level=level)
        tx_a = conn_a.begin()
        first = conn_a.execute(count_sql, {"p": SERENGETI}).scalar()
        print(f"  A, report query 1: {first} Serengeti sightings")

        with db.engine.begin() as conn_b:  # B adds a sighting and commits in between
            new_id = conn_b.execute(insert_sql, {"p": SERENGETI}).lastrowid
            demo_ids.append(new_id)
        print(f"  B: inserts a Serengeti sighting (#{new_id}) and COMMITs")

        second = conn_a.execute(count_sql, {"p": SERENGETI}).scalar()
        verdict = "same snapshot, totals stay consistent" if first == second \
            else "changed mid-report, totals would disagree with the rows"
        print(f"  A, report query 2: {second} Serengeti sightings  -> {verdict}")
        tx_a.commit()
        conn_a.close()

    with db.engine.begin() as conn:
        for i in demo_ids:
            conn.execute(text("DELETE FROM sightings WHERE sighting_id = :id"), {"id": i})
    print(f"\n  (demo rows {demo_ids} deleted again)")
