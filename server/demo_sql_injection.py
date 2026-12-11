"""Stage 3 demo (a): SQL injection protection.

Run from the server/ folder with the venv active:
    python demo_sql_injection.py

It does NOT need the Flask server running (it uses Flask's built-in test
client) and leaves the data exactly as it found it.
"""
from sqlalchemy import func, select

from app import app, report_filters, with_report_joins
from models import Sighting, db

EVIL = "' OR 1=1 -- "


def line(title):
    print("\n" + "=" * 70 + f"\n{title}\n" + "=" * 70)


with app.app_context():
    client = app.test_client()

    # 1) What the app hands to the MySQL driver: SQL text with a placeholder,
    #    and the user's value passed separately. The driver (PyMySQL) escapes
    #    the value before the query goes to MySQL, so it can only ever be data.
    line("1) The report query, built by SQLAlchemy with a malicious status value")
    stmt = with_report_joins(select(func.count()).select_from(Sighting)).where(*report_filters({"status": EVIL}))
    compiled = stmt.compile(dialect=db.engine.dialect)
    print("SQL template (note the %(...)s placeholder):\n ", str(compiled).replace("\n", "\n  "))
    print("\nValue passed separately, escaped by the driver:", compiled.params)

    # 2) For contrast only: what string concatenation WOULD have produced.
    line("2) For contrast: an UNSAFE query built by pasting the value in (never run)")
    unsafe = f"SELECT COUNT(*) FROM sightings ... WHERE species.status_code = '{EVIL}'"
    print(" ", unsafe)
    print("  -> the quote closes the string, OR 1=1 matches every row, -- comments out the rest.")

    # 3) Send the attack through the real API.
    line("3) Sending the attack to GET /api/report?status=...")
    total = client.get("/api/report").get_json()["stats"]["total_sightings"]
    hit = client.get("/api/report", query_string={"status": EVIL}).get_json()["stats"]["total_sightings"]
    print(f"  Report with no filter:        {total} sightings")
    print(f"  Report with status={EVIL!r}: {hit} sightings  (treated as plain text, matches nothing)")

    # 4) Input validation is a second layer: non-numbers never reach SQL at all.
    line("4) Input validation: a species_id of \"1 OR 1=1\"")
    r = client.post("/api/sightings", json={
        "species_id": "1 OR 1=1", "park_id": 1, "sighting_date": "2026-01-01",
        "animal_count": 1, "observer_ids": [1]})
    print(f"  HTTP {r.status_code}: {r.get_json()}")

    # 5) Dangerous text is stored as data, not executed.
    line("5) Saving a note that contains SQL")
    note = "x'); DROP TABLE sightings; --"
    r = client.post("/api/sightings", json={
        "species_id": 1, "park_id": 1, "sighting_date": "2026-01-01",
        "animal_count": 1, "notes": note, "observer_ids": [1]})
    new_id = r.get_json()["sighting_id"]
    saved = client.get(f"/api/sightings/{new_id}").get_json()
    print(f"  Saved as sighting #{new_id}; notes read back as: {saved['notes']!r}")
    still_there = db.session.scalar(select(func.count()).select_from(Sighting))
    print(f"  sightings table still exists and has {still_there} rows")
    client.delete(f"/api/sightings/{new_id}?version={saved['version']}")
    print(f"  (demo row #{new_id} deleted again)")
