// Small wrapper around fetch for the Flask API.
async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (res.status === 204) return null;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = body.errors ? body.errors.join(' ') : body.error || `HTTP ${res.status}`;
    const err = new Error(msg);
    err.status = res.status; // 409 = someone else changed the sighting first
    throw err;
  }
  return body;
}

export const api = {
  getLookups: () => request('/lookups'),
  listSightings: () => request('/sightings'),
  createSighting: (data) => request('/sightings', { method: 'POST', body: JSON.stringify(data) }),
  updateSighting: (id, data) =>
    request(`/sightings/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteSighting: (id, version) =>
    request(`/sightings/${id}?version=${encodeURIComponent(version)}`, { method: 'DELETE' }),
  getReport: (filters) => {
    // Only send filters that have a value
    const qs = new URLSearchParams(
      Object.entries(filters).filter(([, v]) => v !== '' && v != null)
    ).toString();
    return request(`/report${qs ? `?${qs}` : ''}`);
  },
};
