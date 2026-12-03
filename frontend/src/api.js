const API_BASE = import.meta.env.VITE_API_BASE || '';

const TOKEN_STORAGE_KEY = 'traceguard_admin_token';

export function getAdminToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setAdminToken(token) {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearAdminToken() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
}

export async function apiRequest(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  if (options.auth) {
    const token = getAdminToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      message = errData.detail || message;
    } catch {
      // ignore non-json error body
    }
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }

  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return res.json();
  }
  return res;
}

export async function downloadProtectedExport(datasetKind, labelFilter = 'ALL', completedOnly = false) {
  const token = getAdminToken();
  const params = new URLSearchParams({
    label_filter: labelFilter,
    completed_only: String(completedOnly),
  });
  const res = await fetch(`${API_BASE}/api/export/${datasetKind}?${params.toString()}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });

  if (!res.ok) {
    throw new Error(`Export failed with status ${res.status}`);
  }

  const blob = await res.blob();
  const disp = res.headers.get('content-disposition') || '';
  const match = disp.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : `traceguard_${datasetKind}.csv`;

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function buildWsUrl(sessionId) {
  if (API_BASE && API_BASE.startsWith('http')) {
    return API_BASE.replace(/^http/, 'ws') + `/ws/collect/${sessionId}`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws/collect/${sessionId}`;
}
