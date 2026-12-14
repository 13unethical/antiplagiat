export interface AuthUser {
  id: string;
  email: string | null;
  phone?: string | null;
  full_name: string;
  role: "superadmin" | "school_admin" | "teacher" | "user";
  // individual | teacher | org | developer
  account_type?: string;
  // none | pending | verified | rejected
  verification_status?: string;
  org_id: string | null;
  org_name?: string | null;
  has_api_key?: boolean;
  status: string;
}

import { DEMO, demoUser } from "./demo";

export function getUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem("user");
    if (raw) return JSON.parse(raw) as AuthUser;
    return DEMO ? demoUser : null;
  } catch {
    return DEMO ? demoUser : null;
  }
}

export function setAuth(accessToken: string, refreshToken: string, user: AuthUser): void {
  localStorage.setItem("access_token", accessToken);
  localStorage.setItem("refresh_token", refreshToken);
  localStorage.setItem("user", JSON.stringify(user));
}

export function clearAuth(): void {
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("user");
}

export function isAuthenticated(): boolean {
  return getUser() !== null;
}

export async function refreshMe(): Promise<AuthUser | null> {
  if (DEMO || !localStorage.getItem("access_token")) return getUser();
  try {
    const { apiFetch } = await import("./api");
    const me = await apiFetch<AuthUser>("/api/v1/auth/me");
    localStorage.setItem("user", JSON.stringify(me));
    return me;
  } catch {
    return getUser();
  }
}
