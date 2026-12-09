import { create } from 'zustand';

const AUTH_KEY = 'cabinet_auth';
const LEGACY_TOKEN_KEY = 'cabinet_token';

interface StoredAuth {
  token: string | null;
  roles: string[];
}

interface AuthState {
  token: string | null;
  roles: string[];
  isAdmin: boolean;
  login: (token: string, roles: string[]) => void;
  logout: () => void;
}

function readStoredAuth(): StoredAuth {
  try {
    if (typeof window === 'undefined') return { token: null, roles: [] };
    const raw = localStorage.getItem(AUTH_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<StoredAuth>;
      return {
        token: typeof parsed.token === 'string' ? parsed.token : null,
        roles: Array.isArray(parsed.roles) ? parsed.roles : [],
      };
    }
    // Обратная совместимость: старый ключ хранил только токен.
    const legacy = localStorage.getItem(LEGACY_TOKEN_KEY);
    if (legacy) {
      return { token: legacy, roles: [] };
    }
  } catch {
    /* ignore storage errors */
  }
  return { token: null, roles: [] };
}

const initial = readStoredAuth();

export const useAuthStore = create<AuthState>((set) => ({
  token: initial.token,
  roles: initial.roles,
  isAdmin: initial.roles.includes('admin'),
  login: (token, roles) => {
    try {
      localStorage.setItem(AUTH_KEY, JSON.stringify({ token, roles }));
      localStorage.removeItem(LEGACY_TOKEN_KEY);
    } catch {
      /* ignore storage errors */
    }
    set({ token, roles, isAdmin: roles.includes('admin') });
  },
  logout: () => {
    try {
      localStorage.removeItem(AUTH_KEY);
      localStorage.removeItem(LEGACY_TOKEN_KEY);
    } catch {
      /* ignore storage errors */
    }
    set({ token: null, roles: [], isAdmin: false });
  },
}));
