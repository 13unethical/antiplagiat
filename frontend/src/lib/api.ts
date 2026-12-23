import { DEMO, demoData } from "./demo";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");
}

function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("refresh_token");
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function tryRefresh(): Promise<string | null> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;
  try {
    const res = await fetch(`${BASE_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) return null;
    const data = await res.json();
    localStorage.setItem("access_token", data.access_token);
    localStorage.setItem("refresh_token", data.refresh_token);
    return data.access_token as string;
  } catch {
    return null;
  }
}

async function apiFetchInternal<T>(
  path: string,
  options: RequestInit & { authToken?: string },
  retry: boolean,
): Promise<T> {
  const { authToken, ...fetchOptions } = options;
  const token = authToken ?? getStoredToken();

  const headers: Record<string, string> = {
    ...(fetchOptions.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(fetchOptions.headers as Record<string, string>),
  };

  const res = await fetch(`${BASE_URL}${path}`, { ...fetchOptions, headers });

  const hadSession = Boolean(token || getRefreshToken());
  if (res.status === 401 && !retry && !authToken && hadSession) {
    const newToken = await tryRefresh();
    if (newToken) {
      return apiFetchInternal<T>(path, { ...options, authToken: newToken }, true);
    }
    const { clearAuth } = await import("./auth");
    clearAuth();
    if (typeof window !== "undefined") window.location.href = "/login";
    throw new ApiError(401, "Session expired");
  }

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore parse error
    }
    throw new ApiError(res.status, detail);
  }

  // 204 No Content
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export async function downloadPdfReport(
  checkId: string,
  kind: "plagiarism" | "ai" | "flagged",
): Promise<void> {
  if (DEMO) {
    throw new Error("Демо-режим: скачивание отчётов доступно после подключения бэкенда.");
  }
  const { token, filename } = await apiFetch<{ token: string; filename: string }>(
    `/api/v1/checks/${checkId}/pdf-ticket?kind=${kind}`,
  );
  const a = document.createElement("a");
  a.href = `${BASE_URL}/api/v1/checks/pdf-file/${encodeURIComponent(token)}`;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export async function downloadOriginalFile(checkId: string, filename?: string | null): Promise<void> {
  if (DEMO) {
    throw new Error("Демо-режим: скачивание файлов доступно после подключения бэкенда.");
  }
  const token = getStoredToken();
  const res = await fetch(`${BASE_URL}/api/v1/checks/${checkId}/file`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (res.status === 401) {
    const refreshed = await tryRefresh();
    if (!refreshed) throw new ApiError(401, "Unauthorized");
    return downloadOriginalFile(checkId, filename);
  }
  if (!res.ok) {
    let message = "Download failed";
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") message = data.detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, message);
  }
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const star = /filename\*=UTF-8''([^;]+)/i.exec(cd);
  const plain = /filename="([^"]+)"/i.exec(cd);
  const fromHeader = star
    ? decodeURIComponent(star[1])
    : plain
      ? plain[1]
      : null;
  const a = document.createElement("a");
  const url = URL.createObjectURL(blob);
  a.href = url;
  a.download = fromHeader || filename || "file";
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit & { authToken?: string } = {},
): Promise<T> {
  if (DEMO) {
    await new Promise((r) => setTimeout(r, 150));
    const body =
      options.body instanceof FormData
        ? JSON.stringify(Object.fromEntries(Array.from(options.body.entries()).filter(([, v]) => typeof v === "string")))
        : typeof options.body === "string"
        ? options.body
        : undefined;
    return demoData(path, (options.method ?? "GET").toUpperCase(), body) as T;
  }
  return apiFetchInternal<T>(path, options, false);
}
