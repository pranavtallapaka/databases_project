"""SQLAlchemy ORM models that mirror db/schema.sql.

The tables are created by schema.sql (not by db.create_all()), so the
SQL file stays the single source of truth for keys, CHECKs and indexes.
"""
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Enum, ForeignKey

db = SQLAlchemy()

BEHAVIORS = ["Feeding", "Resting", "Moving", "Breeding", "Other"]

# Junction table for the many-to-many sightings <-> observers relationship.
sighting_observers = db.Table(
    "sighting_observers",
    db.Column("sighting_id", db.Integer,
              ForeignKey("sightings.sighting_id", ondelete="CASCADE"), primary_key=True),
    db.Column("observer_id", db.Integer,
              ForeignKey("observers.observer_id"), primary_key=True),
)


class Park(db.Model):
    __tablename__ = "parks"
    park_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    region = db.Column(db.String(100), nullable=False)
    area_km2 = db.Column(db.Numeric(10, 2), nullable=False)


class ConservationStatus(db.Model):
    __tablename__ = "conservation_statuses"
    status_code = db.Column(db.String(2), primary_key=True)
    label = db.Column(db.String(40), nullable=False, unique=True)
    severity = db.Column(db.SmallInteger, nullable=False, unique=True)


class Species(db.Model):
    __tablename__ = "species"
    species_id = db.Column(db.Integer, primary_key=True)
    common_name = db.Column(db.String(100), nullable=False, unique=True)
    scientific_name = db.Column(db.String(150), nullable=False, unique=True)
    status_code = db.Column(db.String(2), ForeignKey("conservation_statuses.status_code"), nullable=False)
    status = db.relationship(ConservationStatus)


class Observer(db.Model):
    __tablename__ = "observers"
    observer_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), nullable=False, unique=True)
    role = db.Column(Enum("Ranger", "Researcher", "Volunteer"), nullable=False)


class Sighting(db.Model):
    """Main table for Requirement 1."""
    __tablename__ = "sightings"
    sighting_id = db.Column(db.Integer, primary_key=True)
    species_id = db.Column(db.Integer, ForeignKey("species.species_id"), nullable=False)
    park_id = db.Column(db.Integer, ForeignKey("parks.park_id"), nullable=False)
    sighting_date = db.Column(db.Date, nullable=False)
    animal_count = db.Column(db.Integer, nullable=False)
    behavior = db.Column(Enum(*BEHAVIORS), nullable=False, default="Other")
    notes = db.Column(db.String(500))
    # Bumped by 1 on every update. The client sends back the version it loaded;
    # if it no longer matches, someone else saved in between (see update_sighting).
    version = db.Column(db.Integer, nullable=False, default=1)

    species = db.relationship(Species)
    park = db.relationship(Park)
    # Assigning a new list to .observers makes SQLAlchemy insert/delete
    # the matching rows in sighting_observers automatically.
    observers = db.relationship(Observer, secondary=sighting_observers,
                                order_by=Observer.name)

    def to_dict(self):
        return {
            "sighting_id": self.sighting_id,
            "species_id": self.species_id,
            "park_id": self.park_id,
            "sighting_date": self.sighting_date.isoformat(),
            "animal_count": self.animal_count,
            "behavior": self.behavior,
            "notes": self.notes,
            "version": self.version,
            "species_name": self.species.common_name,
            "park_name": self.park.name,
            "observer_names": ", ".join(o.name for o in self.observers),
            "observer_ids": [o.observer_id for o in self.observers],
        }
