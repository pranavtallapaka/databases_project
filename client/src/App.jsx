import { useEffect, useState } from 'react';
import { api } from './api.js';
import SightingsPage from './components/SightingsPage.jsx';
import ReportPage from './components/ReportPage.jsx';

export default function App() {
  const [tab, setTab] = useState('manage');
  const [lookups, setLookups] = useState(null);
  const [error, setError] = useState('');

  // Load parks, species, observers, statuses FROM THE DATABASE once.
  // These populate every dropdown and checkbox list in the app.
  useEffect(() => {
    api.getLookups().then(setLookups).catch((e) => setError(e.message));
  }, []);

  return (
    <div className="app">
      <header>
        <h1>Wildlife Sightings Tracker</h1>
        <nav>
          <button className={tab === 'manage' ? 'active' : ''} onClick={() => setTab('manage')}>
            Manage Sightings
          </button>
          <button className={tab === 'report' ? 'active' : ''} onClick={() => setTab('report')}>
            Sightings Report
          </button>
        </nav>
      </header>

      <main>
        {error && <p className="error">Could not reach the API: {error}</p>}
        {!lookups && !error && <p>Loading…</p>}
        {lookups && tab === 'manage' && <SightingsPage lookups={lookups} />}
        {lookups && tab === 'report' && <ReportPage lookups={lookups} />}
      </main>
    </div>
  );
}
