import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "@/lib/api";

export const AUTH_QUERY_KEY = ["auth", "me"] as const;
const GUEST_TOKEN_STORAGE_KEY = "rti_guest_token";

export interface AuthUser {
  id: string;
  email: string | null;
  phone: string | null;
  role: "citizen" | "admin" | string;
  full_name: string | null;
  preferred_language: string;
  bpl_card_holder: boolean;
}

export interface AuthResponse {
  user: AuthUser;
  claimed_drafts: number;
}

export interface LoginPayload {
  identifier: string;
  password: string;
  guest_token?: string | null;
}

export interface RegisterPayload {
  email?: string | null;
  phone?: string | null;
  password: string;
  full_name?: string | null;
  preferred_language?: string;
  guest_token?: string | null;
}

export function getGuestToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(GUEST_TOKEN_STORAGE_KEY);
}

export function clearGuestToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(GUEST_TOKEN_STORAGE_KEY);
}

async function fetchCurrentUser(): Promise<AuthUser | null> {
  try {
    return await api.get<AuthUser>("/api/auth/me");
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      return null;
    }
    throw err;
  }
}

export function useAuth() {
  const queryClient = useQueryClient();

  const meQuery = useQuery({
    queryKey: AUTH_QUERY_KEY,
    queryFn: fetchCurrentUser,
    retry: false,
  });

  const loginMutation = useMutation({
    mutationFn: (payload: LoginPayload) =>
      api.post<AuthResponse>("/api/auth/login", {
        ...payload,
        guest_token: payload.guest_token ?? getGuestToken(),
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(AUTH_QUERY_KEY, data.user);
      clearGuestToken();
      queryClient.invalidateQueries({ queryKey: ["rtis"] });
    },
  });

  const registerMutation = useMutation({
    mutationFn: (payload: RegisterPayload) =>
      api.post<AuthResponse>("/api/auth/register", {
        ...payload,
        guest_token: payload.guest_token ?? getGuestToken(),
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(AUTH_QUERY_KEY, data.user);
      clearGuestToken();
      queryClient.invalidateQueries({ queryKey: ["rtis"] });
    },
  });

  const logoutMutation = useMutation({
    mutationFn: () => api.post<void>("/api/auth/logout"),
    onSuccess: () => {
      queryClient.setQueryData(AUTH_QUERY_KEY, null);
      queryClient.invalidateQueries({ queryKey: ["rtis"] });
    },
  });

  return {
    user: meQuery.data ?? null,
    isLoading: meQuery.isLoading,
    isAuthenticated: Boolean(meQuery.data),
    isAdmin: meQuery.data?.role === "admin",
    error: meQuery.error,
    login: loginMutation.mutateAsync,
    loginState: loginMutation,
    register: registerMutation.mutateAsync,
    registerState: registerMutation,
    logout: logoutMutation.mutateAsync,
    logoutState: logoutMutation,
  };
}
