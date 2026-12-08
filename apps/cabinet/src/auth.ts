import { create } from 'zustand';

const TOKEN_KEY = 'cabinet_token';

interface AuthState {
  token: string | null;
  roles: string[];
  login: (token: string, roles: string[]) => void;
  logout: () => void;
}

function readStoredToken(): string | null {
  try {
    return typeof window !== 'undefined' ? localStorage.getItem(TOKEN_KEY) : null;
  } catch {
    return null;
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  token: readStoredToken(),
  roles: [],
  login: (token, roles) => {
    try {
      localStorage.setItem(TOKEN_KEY, token);
    } catch {
      /* ignore storage errors */
    }
    set({ token, roles });
  },
  logout: () => {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* ignore storage errors */
    }
    set({ token: null, roles: [] });
  },
}));
