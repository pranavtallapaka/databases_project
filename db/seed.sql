-- Sample data.  Run after schema.sql:
--   mysql -u root -p wildlife_tracker < db/seed.sql
USE wildlife_tracker;

INSERT INTO conservation_statuses (status_code, label, severity) VALUES
  ('LC', 'Least Concern',         1),
  ('NT', 'Near Threatened',       2),
  ('VU', 'Vulnerable',            3),
  ('EN', 'Endangered',            4),
  ('CR', 'Critically Endangered', 5);

INSERT INTO parks (name, region, area_km2) VALUES
  ('Serengeti National Park', 'Tanzania',       14763.00),
  ('Kruger National Park',    'South Africa',   19485.00),
  ('Yellowstone',             'United States',   8991.00),
  ('Kaziranga National Park', 'India',            858.00),
  ('Chitwan National Park',   'Nepal',            952.63);

INSERT INTO species (common_name, scientific_name, status_code) VALUES
  ('African Elephant',   'Loxodonta africana',     'EN'),
  ('Lion',               'Panthera leo',           'VU'),
  ('Black Rhinoceros',   'Diceros bicornis',       'CR'),
  ('Gray Wolf',          'Canis lupus',            'LC'),
  ('American Bison',     'Bison bison',            'NT'),
  ('Bengal Tiger',       'Panthera tigris tigris', 'EN'),
  ('Greater One-horned Rhinoceros', 'Rhinoceros unicornis', 'VU'),
  ('Plains Zebra',       'Equus quagga',           'NT'),
  ('Grizzly Bear',       'Ursus arctos horribilis','LC');

INSERT INTO observers (name, email, role) VALUES
  ('Amara Okafor',   'amara.okafor@example.org',   'Ranger'),
  ('Ben Carter',     'ben.carter@example.org',     'Researcher'),
  ('Chen Wei',       'chen.wei@example.org',       'Researcher'),
  ('Diego Ramirez',  'diego.ramirez@example.org',  'Volunteer'),
  ('Priya Sharma',   'priya.sharma@example.org',   'Ranger'),
  ('Sipho Ndlovu',   'sipho.ndlovu@example.org',   'Ranger');

INSERT INTO sightings (species_id, park_id, sighting_date, animal_count, behavior, notes) VALUES
  (1, 1, '2026-06-03', 14, 'Feeding',  'Herd near Seronera river'),
  (2, 1, '2026-06-05',  6, 'Resting',  'Pride under acacia'),
  (8, 1, '2026-06-05', 120,'Moving',   'Migration column heading north'),
  (3, 2, '2026-06-12',  2, 'Feeding',  'Mother and calf'),
  (1, 2, '2026-07-01', 22, 'Moving',   NULL),
  (2, 2, '2026-07-09',  3, 'Breeding', 'Courtship observed'),
  (4, 3, '2026-07-15',  8, 'Moving',   'Lamar Valley pack'),
  (5, 3, '2026-07-20', 45, 'Feeding',  NULL),
  (9, 3, '2026-08-02',  1, 'Feeding',  'Sow at roadside'),
  (6, 4, '2026-08-10',  1, 'Resting',  'Camera trap #7'),
  (7, 4, '2026-08-11',  5, 'Feeding',  'Grassland block B'),
  (6, 5, '2026-08-25',  2, 'Moving',   'Pug marks + visual'),
  (7, 5, '2026-09-04',  3, 'Resting',  NULL),
  (3, 2, '2026-09-18',  1, 'Moving',   'Collared male'),
  (1, 1, '2026-10-02', 30, 'Feeding',  'Large family group'),
  (4, 3, '2026-10-14', 11, 'Breeding', 'Den site, pups visible');

INSERT INTO sighting_observers (sighting_id, observer_id) VALUES
  (1,1),(1,2),(2,1),(3,2),(3,4),(4,6),(5,6),(5,3),(6,6),
  (7,2),(7,4),(8,4),(9,2),(10,5),(10,3),(11,5),(12,5),
  (13,5),(13,4),(14,6),(14,3),(15,1),(16,2);
