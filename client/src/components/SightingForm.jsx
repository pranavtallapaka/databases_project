import { useEffect, useState } from 'react';

const EMPTY = {
  species_id: '',
  park_id: '',
  sighting_date: '',
  animal_count: 1,
  behavior: 'Other',
  notes: '',
  observer_ids: [],
};

// Form used for both "Add" and "Edit".
// All <option>s and checkboxes are generated from `lookups` (DB data).
export default function SightingForm({ lookups, editing, onSave, onCancel }) {
  const [form, setForm] = useState(EMPTY);

  useEffect(() => {
    setForm(
      editing
        ? {
            species_id: editing.species_id,
            park_id: editing.park_id,
            sighting_date: editing.sighting_date,
            animal_count: editing.animal_count,
            behavior: editing.behavior,
            notes: editing.notes || '',
            observer_ids: editing.observer_ids,
          }
        : EMPTY
    );
  }, [editing]);

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  const toggleObserver = (id) =>
    setForm({
      ...form,
      observer_ids: form.observer_ids.includes(id)
        ? form.observer_ids.filter((x) => x !== id)
        : [...form.observer_ids, id],
    });

  const submit = (e) => {
    e.preventDefault();
    onSave({
      ...form,
      // The version this form was loaded at; the server rejects the save (409)
      // if someone else has saved a newer version since.
      version: editing ? editing.version : undefined,
      species_id: Number(form.species_id),
      park_id: Number(form.park_id),
      animal_count: Number(form.animal_count),
    });
  };

  return (
    <form className="card form" onSubmit={submit}>
      <h2>{editing ? `Edit sighting #${editing.sighting_id}` : 'Add a sighting'}</h2>

      <div className="grid">
        <label>
          Species
          <select value={form.species_id} onChange={set('species_id')} required>
            <option value="">— choose —</option>
            {lookups.species.map((s) => (
              <option key={s.species_id} value={s.species_id}>
                {s.common_name} ({s.status_code})
              </option>
            ))}
          </select>
        </label>

        <label>
          Park
          <select value={form.park_id} onChange={set('park_id')} required>
            <option value="">— choose —</option>
            {lookups.parks.map((p) => (
              <option key={p.park_id} value={p.park_id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>

        <label>
          Date
          <input type="date" value={form.sighting_date} onChange={set('sighting_date')} required />
        </label>

        <label>
          Animal count
          <input
            type="number"
            min="1"
            max="10000"
            value={form.animal_count}
            onChange={set('animal_count')}
            required
          />
        </label>

        <label>
          Behavior
          <select value={form.behavior} onChange={set('behavior')}>
            {lookups.behaviors.map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
        </label>

        <label className="wide">
          Notes
          <input type="text" maxLength={500} value={form.notes} onChange={set('notes')} />
        </label>
      </div>

      <fieldset>
        <legend>Observers (writes to sighting_observers)</legend>
        <div className="checks">
          {lookups.observers.map((o) => (
            <label key={o.observer_id} className="check">
              <input
                type="checkbox"
                checked={form.observer_ids.includes(o.observer_id)}
                onChange={() => toggleObserver(o.observer_id)}
              />
              {o.name} <span className="muted">({o.role})</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="actions">
        <button type="submit" className="primary">
          {editing ? 'Save changes' : 'Add sighting'}
        </button>
        {editing && (
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </form>
  );
}
