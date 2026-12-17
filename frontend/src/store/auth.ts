import { create } from 'zustand';

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  is_email_verified: boolean;
  mfa_enabled: boolean;
}

interface AuthState {
  accessToken: string | null;
  user: AuthUser | null;
  setAuth: (token: string | null, user?: AuthUser | null) => void;
  setUser: (user: AuthUser | null) => void;
  clear: () => void;
  isAdmin: () => boolean;
  isAnalyst: () => boolean;
}

export const useAuth = create<AuthState>((set, get) => ({
  accessToken: null,
  user: null,
  setAuth: (token, user) => set((s) => ({ accessToken: token, user: user ?? s.user })),
  setUser: (user) => set({ user }),
  clear: () => set({ accessToken: null, user: null }),
  isAdmin: () => !!get().user?.roles.includes('admin'),
  isAnalyst: () => {
    const roles = get().user?.roles ?? [];
    return roles.includes('admin') || roles.includes('analyst');
  },
}));
