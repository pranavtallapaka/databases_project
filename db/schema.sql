-- =====================================================================
-- Wildlife Sightings Tracker  —  CS348 Project, Stage 2
-- Database: MySQL 8 (also runs on MariaDB 10.6+)
-- Run:  mysql -u root -p < db/schema.sql
-- =====================================================================

DROP DATABASE IF EXISTS wildlife_tracker;
CREATE DATABASE wildlife_tracker CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE wildlife_tracker;

-- ---------------------------------------------------------------------
-- Lookup / supporting tables
-- ---------------------------------------------------------------------

-- Protected areas where sightings happen.
CREATE TABLE parks (
    park_id     INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    region      VARCHAR(100) NOT NULL,
    area_km2    DECIMAL(10,2) NOT NULL CHECK (area_km2 > 0)
);

-- IUCN conservation statuses (lookup table so the report's status
-- dropdown is built from the DB, and statuses have a severity order).
CREATE TABLE conservation_statuses (
    status_code  CHAR(2)     PRIMARY KEY,          -- e.g. 'EN'
    label        VARCHAR(40) NOT NULL UNIQUE,      -- e.g. 'Endangered'
    severity     TINYINT     NOT NULL UNIQUE       -- 1 = least concern ... 5 = critically endangered
);

-- Animal species that can be observed.
CREATE TABLE species (
    species_id       INT AUTO_INCREMENT PRIMARY KEY,
    common_name      VARCHAR(100) NOT NULL UNIQUE,
    scientific_name  VARCHAR(150) NOT NULL UNIQUE,
    status_code      CHAR(2)      NOT NULL,
    CONSTRAINT fk_species_status
        FOREIGN KEY (status_code) REFERENCES conservation_statuses(status_code)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

-- Rangers / researchers / volunteers who record sightings.
CREATE TABLE observers (
    observer_id  INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    email        VARCHAR(150) NOT NULL UNIQUE,
    role         ENUM('Ranger','Researcher','Volunteer') NOT NULL
);

-- ---------------------------------------------------------------------
-- Main table (Requirement 1: insert / update / delete)
-- ---------------------------------------------------------------------
CREATE TABLE sightings (
    sighting_id    INT AUTO_INCREMENT PRIMARY KEY,
    species_id     INT          NOT NULL,
    park_id        INT          NOT NULL,
    sighting_date  DATE         NOT NULL,
    animal_count   INT          NOT NULL CHECK (animal_count BETWEEN 1 AND 10000),
    behavior       ENUM('Feeding','Resting','Moving','Breeding','Other') NOT NULL DEFAULT 'Other',
    notes          VARCHAR(500) NULL,
    version        INT          NOT NULL DEFAULT 1,   -- Stage 3: bumped on every update (concurrency check)
    created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_sighting_species
        FOREIGN KEY (species_id) REFERENCES species(species_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_sighting_park
        FOREIGN KEY (park_id) REFERENCES parks(park_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

-- Many-to-many: which observers recorded each sighting.
-- Rows here are added/removed whenever a sighting is created/edited/deleted
-- (like MeetingOrganizers in the sample application).
CREATE TABLE sighting_observers (
    sighting_id  INT NOT NULL,
    observer_id  INT NOT NULL,
    PRIMARY KEY (sighting_id, observer_id),
    CONSTRAINT fk_so_sighting
        FOREIGN KEY (sighting_id) REFERENCES sightings(sighting_id)
        ON DELETE CASCADE,           -- deleting a sighting removes its observer links
    CONSTRAINT fk_so_observer
        FOREIGN KEY (observer_id) REFERENCES observers(observer_id)
        ON DELETE RESTRICT
);

-- ---------------------------------------------------------------------
-- Indexes (needed for Stage 3; harmless to have now)
-- MySQL already indexes every PRIMARY KEY and UNIQUE column, and
-- InnoDB auto-creates an index for each FOREIGN KEY if none exists.
-- ---------------------------------------------------------------------

-- Report: filter by date range (the most common filter).
CREATE INDEX idx_sightings_date         ON sightings (sighting_date);
-- Report: filter by park + date range.
CREATE INDEX idx_sightings_park_date    ON sightings (park_id, sighting_date);
-- Report: filter by species + date range.
CREATE INDEX idx_sightings_species_date ON sightings (species_id, sighting_date);
-- Report: filter by conservation status (join species -> status).
CREATE INDEX idx_species_status         ON species (status_code);
-- Reverse lookup for the junction table ("which sightings did observer X record?").
CREATE INDEX idx_so_observer            ON sighting_observers (observer_id);
-- Observer checkbox list is sorted by name.
CREATE INDEX idx_observers_name         ON observers (name);
