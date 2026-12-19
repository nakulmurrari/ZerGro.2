const API_BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

export interface PersistedAppState {
  inventory: object[];
  orders: object[];
  plans: object[];
  network: object[];
  surplusOffers: object[];
}

export async function loadAppState(): Promise<PersistedAppState | null> {
  const response = await fetch(`${API_BASE_URL}/api/state`);
  if (!response.ok) {
    throw new Error(`PostgreSQL state request failed (${response.status}).`);
  }

  const body = await response.json();
  return Object.keys(body).length > 0 ? (body as PersistedAppState) : null;
}

export async function saveAppState(state: PersistedAppState): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/state`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ state }),
  });

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `PostgreSQL save failed (${response.status}).`);
  }
}
