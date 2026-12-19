import type { AuthUser, UserRole } from '../types/zergro';

interface DatabaseLoginResponse {
  access_token: string;
  token_type: 'bearer';
  user: AuthUser;
}

const API_BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';
const SESSION_TOKEN_KEY = 'zergro_session_token';

export async function loginWithDatabase(input: {
  role: UserRole;
  accessCode: string;
  identifier: string;
  password: string;
}): Promise<AuthUser> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        role: input.role === 'planner' ? 'demand_planner' : 'shop_network',
        access_code: input.accessCode,
        identifier: input.identifier,
        password: input.password,
      }),
    });
  } catch {
    throw new Error('Unable to sign in right now.');
  }

  if (response.status === 401) {
    throw new Error('Invalid access code, ID, or password.');
  }
  if (!response.ok) {
    throw new Error('Unable to sign in right now.');
  }

  const result = (await response.json()) as DatabaseLoginResponse;
  if (
    !result.access_token ||
    result.token_type !== 'bearer' ||
    !result.user?.id ||
    !result.user.name ||
    !result.user.email ||
    !['planner', 'supermarket'].includes(result.user.role)
  ) {
    throw new Error('Unable to sign in right now.');
  }

  try {
    window.sessionStorage.setItem(SESSION_TOKEN_KEY, result.access_token);
  } catch {
    throw new Error('Unable to sign in right now.');
  }
  return result.user;
}

export async function endDatabaseSession(): Promise<void> {
  let token: string | null = null;
  try {
    token = window.sessionStorage.getItem(SESSION_TOKEN_KEY);
  } catch {
    return;
  }
  if (!token) return;

  try {
    await fetch(`${API_BASE_URL}/api/auth/logout`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    });
  } finally {
    window.sessionStorage.removeItem(SESSION_TOKEN_KEY);
  }
}
