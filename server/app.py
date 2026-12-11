"""Wildlife Sightings Tracker — Flask + SQLAlchemy REST API.

Requirement 1: CRUD on `sightings` (+ supporting table `sighting_observers`)
Requirement 2: filtered report with statistics

Stage 3 concepts (see STAGE3.md for the full write-up):
  * SQL injection: every query is built with SQLAlchemy as a parameterized
    query. User values go to the driver separately from the SQL text (as
    placeholders) and are escaped by it, never pasted into the SQL string.
    Inputs are also validated/converted (to_int, to_date, ...) before use.
  * Transactions + isolation: the engine runs at REPEATABLE READ. Writes lock
    the sighting row (SELECT ... FOR UPDATE) and check a version number so two
    users editing the same sighting can't silently overwrite each other.
"""
import os
from datetime import date

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from sqlalchemy import URL, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import joinedload, selectinload

from models import (BEHAVIORS, ConservationStatus, Observer, Park, Sighting,
                    Species, db, sighting_observers)

load_dotenv()

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = URL.create(
    "mysql+pymysql",
    username=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", ""),  # URL.create escapes @, :, / etc. safely
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "3306")),
    database=os.getenv("DB_NAME", "wildlife_tracker"),
)
app.config["SQLALCHEMY_ECHO"] = os.getenv("SQL_ECHO") == "1"  # SQL_ECHO=1 prints every SQL statement + its bound parameters
# Isolation level for every transaction this app runs (see STAGE3.md, section 3).
# REPEATABLE READ gives each transaction one consistent snapshot, so the four
# report queries always agree with each other even while other users write.
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"isolation_level": "REPEATABLE READ"}
db.init_app(app)

# MySQL error codes for "deadlock found" and "lock wait timeout exceeded".
RETRYABLE_LOCK_ERRORS = {1213, 1205}


@app.errorhandler(OperationalError)
def handle_lock_error(err):
    """If two transactions deadlock, MySQL rolls one back. Undo our session and
    tell the client to try again instead of crashing with a 500."""
    db.session.rollback()
    code = getattr(err.orig, "args", [None])[0]
    if code in RETRYABLE_LOCK_ERRORS:
        return jsonify(error="The database was busy with another user's change. Please try again."), 503
    raise err


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def to_date(v):
    try:
        return date.fromisoformat(v)
    except (TypeError, ValueError):
        return None


def num(v):
    """Convert DB Decimal/None to a JSON-friendly number."""
    return None if v is None else float(v)


def validate_sighting(body):
    """Validate a create/update request body. Returns (errors, data)."""
    errors = []
    notes = (body.get("notes") or "").strip()
    raw_ids = body.get("observer_ids") or []
    data = {
        "species_id": to_int(body.get("species_id")),
        "park_id": to_int(body.get("park_id")),
        "sighting_date": to_date(body.get("sighting_date")),
        "animal_count": to_int(body.get("animal_count")),
        "behavior": body.get("behavior") or "Other",
        "notes": notes[:500] or None,
        "observer_ids": sorted({i for i in map(to_int, raw_ids) if i is not None})
        if isinstance(raw_ids, list) else [],
    }
    if data["species_id"] is None:
        errors.append("Species is required (pick one from the list).")
    if data["park_id"] is None:
        errors.append("Park is required (pick one from the list).")
    if data["sighting_date"] is None:
        errors.append("Date must be YYYY-MM-DD.")
    if data["animal_count"] is None or not 1 <= data["animal_count"] <= 10000:
        errors.append("Animal count must be between 1 and 10000.")
    if data["behavior"] not in BEHAVIORS:
        errors.append("Invalid behavior.")
    if not data["observer_ids"]:
        errors.append("Select at least one observer.")
    return errors, data


def apply_sighting(sighting, data):
    """Copy validated data onto a Sighting, including its observer links.

    Raises LookupError if a species/park/observer id doesn't exist.
    """
    if db.session.get(Species, data["species_id"]) is None or \
       db.session.get(Park, data["park_id"]) is None:
        raise LookupError
    observers = db.session.scalars(
        select(Observer).where(Observer.observer_id.in_(data["observer_ids"]))
    ).all()
    if len(observers) != len(data["observer_ids"]):
        raise LookupError

    sighting.species_id = data["species_id"]
    sighting.park_id = data["park_id"]
    sighting.sighting_date = data["sighting_date"]
    sighting.animal_count = data["animal_count"]
    sighting.behavior = data["behavior"]
    sighting.notes = data["notes"]
    # Replacing the list => SQLAlchemy DELETEs old and INSERTs new rows
    # in sighting_observers, in the same transaction as the sighting.
    sighting.observers = observers


BAD_REFERENCE = {"error": "Referenced species, park, or observer does not exist."}
STALE_EDIT = {"error": "Someone else changed this sighting after you opened it. "
                       "The latest version has been loaded, so please review it and save again."}


def lock_sighting(sighting_id):
    """SELECT ... FOR UPDATE: read the row and hold an exclusive lock on it until
    this transaction commits or rolls back. A second user trying to save or
    delete the same sighting waits here until the first one is finished."""
    return db.session.scalars(
        select(Sighting)
        .where(Sighting.sighting_id == sighting_id)
        .with_for_update()
        .execution_options(populate_existing=True)  # re-read, don't trust a cached copy
    ).first()


# ---------------------------------------------------------------------
# Lookups — used to build dropdowns / checkboxes DYNAMICALLY (point c)
# ---------------------------------------------------------------------
@app.get("/api/lookups")
def lookups():
    parks = db.session.scalars(select(Park).order_by(Park.name)).all()
    species = db.session.scalars(
        select(Species).options(joinedload(Species.status)).order_by(Species.common_name)
    ).all()
    observers = db.session.scalars(select(Observer).order_by(Observer.name)).all()
    statuses = db.session.scalars(
        select(ConservationStatus).order_by(ConservationStatus.severity.desc())
    ).all()
    return jsonify(
        parks=[{"park_id": p.park_id, "name": p.name, "region": p.region} for p in parks],
        species=[{
            "species_id": s.species_id,
            "common_name": s.common_name,
            "scientific_name": s.scientific_name,
            "status_code": s.status_code,
            "status_label": s.status.label,
        } for s in species],
        observers=[{"observer_id": o.observer_id, "name": o.name, "role": o.role} for o in observers],
        statuses=[{"status_code": s.status_code, "label": s.label} for s in statuses],
        behaviors=BEHAVIORS,
    )


# ---------------------------------------------------------------------
# Requirement 1 — CRUD on sightings
# ---------------------------------------------------------------------
def sighting_query():
    return select(Sighting).options(
        joinedload(Sighting.species),
        joinedload(Sighting.park),
        selectinload(Sighting.observers),
    )


@app.get("/api/sightings")
def list_sightings():
    rows = db.session.scalars(
        sighting_query().order_by(Sighting.sighting_date.desc(), Sighting.sighting_id.desc())
    ).all()
    return jsonify([s.to_dict() for s in rows])


@app.get("/api/sightings/<int:sighting_id>")
def get_sighting(sighting_id):
    s = db.session.scalars(sighting_query().where(Sighting.sighting_id == sighting_id)).first()
    if s is None:
        return jsonify(error="Not found"), 404
    return jsonify(s.to_dict())


@app.post("/api/sightings")
def create_sighting():
    errors, data = validate_sighting(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    try:
        sighting = Sighting()
        apply_sighting(sighting, data)
        db.session.add(sighting)
        db.session.commit()  # one transaction: sightings row + sighting_observers rows
        return jsonify(sighting_id=sighting.sighting_id), 201
    except (LookupError, IntegrityError):
        db.session.rollback()
        return jsonify(BAD_REFERENCE), 400


@app.put("/api/sightings/<int:sighting_id>")
def update_sighting(sighting_id):
    body = request.get_json(silent=True) or {}
    errors, data = validate_sighting(body)
    expected_version = to_int(body.get("version"))
    if expected_version is None:
        errors.append("Missing version (reload the sighting and try again).")
    if errors:
        return jsonify(errors=errors), 400

    # --- transaction starts here (SQLAlchemy begins it on the first query) ---
    sighting = lock_sighting(sighting_id)          # SELECT ... FOR UPDATE
    if sighting is None:
        db.session.rollback()
        return jsonify(error="Not found"), 404
    if sighting.version != expected_version:       # optimistic check: was the form stale?
        db.session.rollback()
        return jsonify(STALE_EDIT), 409
    try:
        apply_sighting(sighting, data)
        sighting.version += 1                      # anyone holding the old version is now stale
        db.session.commit()  # UPDATE sightings + DELETE/INSERT sighting_observers, all or nothing
        return jsonify(sighting_id=sighting_id, version=sighting.version)
    except (LookupError, IntegrityError):
        db.session.rollback()
        return jsonify(BAD_REFERENCE), 400


@app.delete("/api/sightings/<int:sighting_id>")
def delete_sighting(sighting_id):
    expected_version = to_int(request.args.get("version"))
    sighting = lock_sighting(sighting_id)          # SELECT ... FOR UPDATE
    if sighting is None:
        db.session.rollback()
        return jsonify(error="Not found"), 404
    if expected_version is not None and sighting.version != expected_version:
        db.session.rollback()                      # don't delete something you haven't seen
        return jsonify(STALE_EDIT), 409
    db.session.delete(sighting)  # its sighting_observers rows are removed too
    db.session.commit()
    return "", 204


# ---------------------------------------------------------------------
# Requirement 2 — Filtered report + statistics
# Every filter is optional. Each one adds a .where() condition; the
# values are bound parameters, never part of the SQL string.
# ---------------------------------------------------------------------
def report_filters(args):
    conds = []
    start, end = to_date(args.get("startDate")), to_date(args.get("endDate"))
    if start:
        conds.append(Sighting.sighting_date >= start)
    if end:
        conds.append(Sighting.sighting_date <= end)
    if (park_id := to_int(args.get("parkId"))) is not None:
        conds.append(Sighting.park_id == park_id)
    if (species_id := to_int(args.get("speciesId"))) is not None:
        conds.append(Sighting.species_id == species_id)
    if status := args.get("status"):
        # Even a value like  ' OR 1=1 --  is safe here: it is sent as a bound
        # parameter, so MySQL compares it as plain text and simply matches nothing.
        conds.append(Species.status_code == status)
    if (min_count := to_int(args.get("minCount"))) is not None:
        conds.append(Sighting.animal_count >= min_count)
    if (max_count := to_int(args.get("maxCount"))) is not None:
        conds.append(Sighting.animal_count <= max_count)
    return conds


def with_report_joins(stmt):
    return (stmt.join(Species, Species.species_id == Sighting.species_id)
                .join(ConservationStatus, ConservationStatus.status_code == Species.status_code)
                .join(Park, Park.park_id == Sighting.park_id))


@app.get("/api/report")
def report():
    # All four queries below run inside ONE read transaction (SQLAlchemy opens it
    # on the first query and it ends when the request finishes). Under
    # REPEATABLE READ they all read the same snapshot, so the totals always
    # match the rows, even if another user adds a sighting halfway through.
    conds = report_filters(request.args)

    # Number of observers per sighting (correlated subquery)
    observer_count = (
        select(func.count())
        .where(sighting_observers.c.sighting_id == Sighting.sighting_id)
        .scalar_subquery()
    )

    # 1) Matching sightings
    rows = db.session.execute(
        with_report_joins(select(
            Sighting.sighting_id, Sighting.sighting_date, Species.common_name,
            ConservationStatus.label, Park.name, Sighting.animal_count,
            Sighting.behavior, observer_count.label("observer_count"),
        )).where(*conds).order_by(Sighting.sighting_date, Sighting.sighting_id)
    ).all()

    # 2) Summary statistics over the same filtered set
    s = db.session.execute(
        with_report_joins(select(
            func.count().label("total_sightings"),
            func.coalesce(func.sum(Sighting.animal_count), 0).label("total_animals"),
            func.round(func.avg(Sighting.animal_count), 2).label("avg_group_size"),
            func.max(Sighting.animal_count).label("max_group_size"),
            func.count(func.distinct(Sighting.species_id)).label("distinct_species"),
            func.count(func.distinct(Sighting.park_id)).label("distinct_parks"),
        )).where(*conds)
    ).one()

    # Total observer links for the filtered sightings -> average per sighting
    links = db.session.scalar(
        with_report_joins(
            select(func.count()).select_from(sighting_observers)
            .join(Sighting, Sighting.sighting_id == sighting_observers.c.sighting_id)
        ).where(*conds)
    )

    # 3) Breakdown per species
    animals = func.sum(Sighting.animal_count).label("animals")
    by_species = db.session.execute(
        with_report_joins(select(
            Species.common_name, ConservationStatus.label,
            func.count().label("sightings"), animals,
            func.round(func.avg(Sighting.animal_count), 2).label("avg_group_size"),
        )).where(*conds)
        .group_by(Species.species_id, Species.common_name, ConservationStatus.label)
        .order_by(animals.desc())
    ).all()

    return jsonify(
        rows=[{
            "sighting_id": r.sighting_id,
            "sighting_date": r.sighting_date.isoformat(),
            "species_name": r.common_name,
            "status_label": r.label,
            "park_name": r.name,
            "animal_count": r.animal_count,
            "behavior": r.behavior,
            "observer_count": r.observer_count,
        } for r in rows],
        stats={
            "total_sightings": s.total_sightings,
            "total_animals": int(s.total_animals),
            "avg_group_size": num(s.avg_group_size),
            "max_group_size": s.max_group_size,
            "distinct_species": s.distinct_species,
            "distinct_parks": s.distinct_parks,
            "avg_observers": round(links / s.total_sightings, 2) if s.total_sightings else None,
        },
        bySpecies=[{
            "species_name": b.common_name,
            "status_label": b.label,
            "sightings": b.sightings,
            "animals": int(b.animals),
            "avg_group_size": num(b.avg_group_size),
        } for b in by_species],
    )


if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", 5001)), debug=True)
