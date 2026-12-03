const API_BASE = import.meta.env.VITE_API_BASE || '';

const TOKEN_STORAGE_KEY = 'traceguard_admin_token';

export function getAdminToken() {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setAdminToken(token) {
  if (typeof window === 'undefined') return;
  window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearAdminToken() {
  if (typeof window === 'undefined') return;
  window.localStorage.removeItem(TOKEN_STORAGE_KEY);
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
    const rawText = await res.text();
    try {
      const errData = JSON.parse(rawText);
      message = errData.detail || message;
    } catch {
      if (rawText && rawText.length < 240) {
        message = `${message}: ${rawText}`;
      }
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
  if (!token) {
    throw new Error('Administrator session expired. Please sign in again.');
  }

  const params = new URLSearchParams({
    label_filter: labelFilter,
    completed_only: String(completedOnly),
  });

  const res = await fetch(`${API_BASE}/api/export/${datasetKind}?${params.toString()}`, {
    method: 'GET',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!res.ok) {
    let detail = `Export failed (${res.status})`;
    try {
      const errJson = await res.json();
      detail = errJson.detail || detail;
    } catch {
      // ignore non-json body
    }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }

  const textOrBlob = await res.blob();
  const disp = res.headers.get('content-disposition') || '';
  const match = disp.match(/filename="?([^"]+)"?/i);
  const ext = datasetKind === 'complete_json' || datasetKind === 'metadata' ? 'json' : 'csv';
  const filename = match ? match[1] : `traceguard_${datasetKind}_${labelFilter.toLowerCase()}.${ext}`;

  const url = window.URL.createObjectURL(textOrBlob);
  const a = document.createElement('a');
  a.style.display = 'none';
  a.href = url;
  a.download = filename;
  a.rel = 'noopener noreferrer';
  document.body.appendChild(a);
  a.click();

  // Delay cleanup so browsers never cancel large/async blob saves
  window.setTimeout(() => {
    a.remove();
    window.URL.revokeObjectURL(url);
  }, 10000);

  return { filename, bytes: textOrBlob.size };
}

export function buildWsUrl(sessionId) {
  if (API_BASE && API_BASE.startsWith('http')) {
    return API_BASE.replace(/^http/, 'ws') + `/ws/collect/${sessionId}`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws/collect/${sessionId}`;
}
