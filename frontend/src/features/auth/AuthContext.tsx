import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type PropsWithChildren,
} from 'react';

import { ApiError } from '../../services/api';
import { clearAccessToken, getAccessToken, setAccessToken } from '../../services/authStorage';
import { authService, type UserResponse } from './authService';

type AuthContextValue = {
  user: UserResponse | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  updateUser: (user: UserResponse) => void;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: PropsWithChildren) {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const token = getAccessToken();
    if (!token) {
      setIsLoading(false);
      return () => {
        active = false;
      };
    }

    void authService.getCurrentUser()
      .then((restoredUser) => {
        if (active) setUser(restoredUser);
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 401) clearAccessToken();
        setUser(null);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const tokenResponse = await authService.login({ email, password });
    setAccessToken(tokenResponse.access_token);
    try {
      const authenticatedUser = await authService.getCurrentUser();
      setUser(authenticatedUser);
    } catch (error) {
      clearAccessToken();
      setUser(null);
      throw error;
    }
  }, []);

  const logout = useCallback(() => {
    clearAccessToken();
    setUser(null);
  }, []);

  const updateUser = useCallback((updatedUser: UserResponse) => setUser(updatedUser), []);

  const value = useMemo(() => ({ user, isLoading, login, logout, updateUser }), [user, isLoading, login, logout, updateUser]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
