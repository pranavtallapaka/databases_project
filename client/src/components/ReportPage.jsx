import { useEffect, useState } from 'react';
import { api } from '../api.js';

const NO_FILTERS = {
  startDate: '',
  endDate: '',
  parkId: '',
  speciesId: '',
  status: '',
  minCount: '',
  maxCount: '',
};

// Requirement 2: user picks filters -> report of matching sightings + stats.
// Park, species and status dropdowns are built from DB data (lookups).
export default function ReportPage({ lookups }) {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [report, setReport] = useState(null);
  const [error, setError] = useState('');

  const run = (f = filters) =>
    api
      .getReport(f)
      .then((r) => {
        setReport(r);
        setError('');
      })
      .catch((e) => setError(e.message));

  useEffect(() => {
    run(NO_FILTERS);
  }, []);

  const set = (field) => (e) => setFilters({ ...filters, [field]: e.target.value });

  const reset = () => {
    setFilters(NO_FILTERS);
    run(NO_FILTERS);
  };

  const st = report?.stats;

  return (
    <>
      <form
        className="card form"
        onSubmit={(e) => {
          e.preventDefault();
          run();
        }}
      >
        <h2>Report filters</h2>
        <div className="grid">
          <label>
            From date
            <input type="date" value={filters.startDate} onChange={set('startDate')} />
          </label>
          <label>
            To date
            <input type="date" value={filters.endDate} onChange={set('endDate')} />
          </label>
          <label>
            Park
            <select value={filters.parkId} onChange={set('parkId')}>
              <option value="">All parks</option>
              {lookups.parks.map((p) => (
                <option key={p.park_id} value={p.park_id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Species
            <select value={filters.speciesId} onChange={set('speciesId')}>
              <option value="">All species</option>
              {lookups.species.map((s) => (
                <option key={s.species_id} value={s.species_id}>
                  {s.common_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Conservation status
            <select value={filters.status} onChange={set('status')}>
              <option value="">All statuses</option>
              {lookups.statuses.map((s) => (
                <option key={s.status_code} value={s.status_code}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Min animals
            <input type="number" min="1" value={filters.minCount} onChange={set('minCount')} />
          </label>
          <label>
            Max animals
            <input type="number" min="1" value={filters.maxCount} onChange={set('maxCount')} />
          </label>
        </div>
        <div className="actions">
          <button type="submit" className="primary">
            Run report
          </button>
          <button type="button" onClick={reset}>
            Clear filters
          </button>
        </div>
      </form>

      {error && <p className="error">{error}</p>}

      {report && (
        <>
          <section className="stats">
            <Stat label="Sightings" value={st.total_sightings} />
            <Stat label="Total animals" value={st.total_animals} />
            <Stat label="Avg group size" value={st.avg_group_size ?? '—'} />
            <Stat label="Largest group" value={st.max_group_size ?? '—'} />
            <Stat label="Distinct species" value={st.distinct_species} />
            <Stat label="Parks" value={st.distinct_parks} />
            <Stat label="Avg observers / sighting" value={st.avg_observers ?? '—'} />
          </section>

          <section className="card">
            <h2>By species</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Species</th>
                    <th>Status</th>
                    <th className="num">Sightings</th>
                    <th className="num">Animals</th>
                    <th className="num">Avg group</th>
                  </tr>
                </thead>
                <tbody>
                  {report.bySpecies.map((b) => (
                    <tr key={b.species_name}>
                      <td>{b.species_name}</td>
                      <td>{b.status_label}</td>
                      <td className="num">{b.sightings}</td>
                      <td className="num">{b.animals}</td>
                      <td className="num">{b.avg_group_size}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card">
            <h2>Matching sightings ({report.rows.length})</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Date</th>
                    <th>Species</th>
                    <th>Status</th>
                    <th>Park</th>
                    <th className="num">Count</th>
                    <th>Behavior</th>
                    <th className="num">Observers</th>
                  </tr>
                </thead>
                <tbody>
                  {report.rows.map((r) => (
                    <tr key={r.sighting_id}>
                      <td>{r.sighting_id}</td>
                      <td>{r.sighting_date}</td>
                      <td>{r.species_name}</td>
                      <td>{r.status_label}</td>
                      <td>{r.park_name}</td>
                      <td className="num">{r.animal_count}</td>
                      <td>{r.behavior}</td>
                      <td className="num">{r.observer_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  );
}

function Stat({ label, value }) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}
