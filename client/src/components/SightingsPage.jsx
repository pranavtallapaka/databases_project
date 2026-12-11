import { useEffect, useState } from 'react';
import { api } from '../api.js';
import SightingForm from './SightingForm.jsx';

// Requirement 1: insert / update / delete sightings.
export default function SightingsPage({ lookups }) {
  const [sightings, setSightings] = useState([]);
  const [editing, setEditing] = useState(null);
  const [message, setMessage] = useState(null);

  const load = () =>
    api
      .listSightings()
      .then((rows) => {
        setSightings(rows);
        return rows;
      })
      .catch((e) => flash(e.message, true));

  useEffect(() => {
    load();
  }, []);

  const flash = (text, isError = false) => {
    setMessage({ text, isError });
    setTimeout(() => setMessage(null), isError ? 8000 : 4000);
  };

  // Another user saved this sighting first (HTTP 409): reload the list and
  // put the LATEST copy into the form, so this user can review and re-save.
  const handleConflict = async (e, id) => {
    flash(e.message, true);
    const rows = await load();
    const fresh = rows?.find((r) => r.sighting_id === id);
    setEditing(fresh || null);
  };

  const save = async (data) => {
    try {
      if (editing) {
        await api.updateSighting(editing.sighting_id, data);
        flash(`Sighting #${editing.sighting_id} updated.`);
        setEditing(null);
      } else {
        const { sighting_id } = await api.createSighting(data);
        flash(`Sighting #${sighting_id} added.`);
      }
      load();
    } catch (e) {
      if (e.status === 409 && editing) return handleConflict(e, editing.sighting_id);
      flash(e.message, true);
      if (e.status === 404) {
        setEditing(null);
        load();
      }
    }
  };

  const remove = async (s) => {
    if (!window.confirm(`Delete sighting #${s.sighting_id} (${s.species_name})?`)) return;
    try {
      await api.deleteSighting(s.sighting_id, s.version);
      flash(`Sighting #${s.sighting_id} deleted.`);
      if (editing?.sighting_id === s.sighting_id) setEditing(null);
      load();
    } catch (e) {
      flash(e.message, true);
      load();
    }
  };

  return (
    <>
      {message && <p className={message.isError ? 'error' : 'success'}>{message.text}</p>}

      <SightingForm
        lookups={lookups}
        editing={editing}
        onSave={save}
        onCancel={() => setEditing(null)}
      />

      <section className="card">
        <h2>All sightings ({sightings.length})</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Date</th>
                <th>Species</th>
                <th>Park</th>
                <th className="num">Count</th>
                <th>Behavior</th>
                <th>Observers</th>
                <th>Notes</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {sightings.map((s) => (
                <tr key={s.sighting_id} className={editing?.sighting_id === s.sighting_id ? 'editing' : ''}>
                  <td>{s.sighting_id}</td>
                  <td>{s.sighting_date}</td>
                  <td>{s.species_name}</td>
                  <td>{s.park_name}</td>
                  <td className="num">{s.animal_count}</td>
                  <td>{s.behavior}</td>
                  <td>{s.observer_names}</td>
                  <td className="muted">{s.notes}</td>
                  <td className="row-actions">
                    <button onClick={() => setEditing(s)}>Edit</button>
                    <button className="danger" onClick={() => remove(s)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
