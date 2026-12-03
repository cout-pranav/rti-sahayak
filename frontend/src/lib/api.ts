const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

const CSRF_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export interface ApiErrorPayload {
  detail?: string | { message?: string; code?: string; [key: string]: unknown };
  message?: string;
  code?: string;
  [key: string]: unknown;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, message: string, code = "API_ERROR", details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

function resolveCsrfToken(): string | null {
  return getCookie("csrf_token") ?? getCookie("XSRF-TOKEN");
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  const contentType = response.headers.get("content-type") ?? "";
  let payload: ApiErrorPayload | string | null = null;

  if (contentType.includes("application/json")) {
    payload = (await response.json().catch(() => null)) as ApiErrorPayload | null;
  } else {
    payload = await response.text().catch(() => null);
  }

  if (payload && typeof payload === "object") {
    const detail = payload.detail;
    if (typeof detail === "string") {
      return new ApiError(response.status, detail, payload.code ?? "API_ERROR", payload);
    }
    if (detail && typeof detail === "object") {
      return new ApiError(
        response.status,
        detail.message ?? response.statusText ?? "Request failed",
        detail.code ?? payload.code ?? "API_ERROR",
        payload,
      );
    }
    return new ApiError(
      response.status,
      payload.message ?? response.statusText ?? "Request failed",
      payload.code ?? "API_ERROR",
      payload,
    );
  }

  const message =
    typeof payload === "string" && payload.trim().length > 0
      ? payload
      : response.statusText || `HTTP ${response.status}`;

  return new ApiError(response.status, message, "API_ERROR", payload);
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
}

export async function apiFetch<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { body, headers: customHeaders, method = "GET", ...rest } = options;
  const upperMethod = method.toUpperCase();
  const headers = new Headers(customHeaders);

  if (body !== undefined && !(body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (CSRF_METHODS.has(upperMethod) && !headers.has("X-CSRF-Token")) {
    const csrfToken = resolveCsrfToken();
    if (csrfToken) {
      headers.set("X-CSRF-Token", csrfToken);
    }
  }

  const url = path.startsWith("http")
    ? path
    : `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;

  const response = await fetch(url, {
    ...rest,
    method: upperMethod,
    headers,
    credentials: "include",
    body:
      body === undefined
        ? undefined
        : body instanceof FormData
          ? body
          : JSON.stringify(body),
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }

  return (await response.text()) as unknown as T;
}

export const api = {
  get: <T>(path: string, options?: Omit<ApiRequestOptions, "method" | "body">) =>
    apiFetch<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: Omit<ApiRequestOptions, "method" | "body">) =>
    apiFetch<T>(path, { ...options, method: "POST", body }),
  put: <T>(path: string, body?: unknown, options?: Omit<ApiRequestOptions, "method" | "body">) =>
    apiFetch<T>(path, { ...options, method: "PUT", body }),
  patch: <T>(path: string, body?: unknown, options?: Omit<ApiRequestOptions, "method" | "body">) =>
    apiFetch<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(path: string, options?: Omit<ApiRequestOptions, "method">) =>
    apiFetch<T>(path, { ...options, method: "DELETE" }),
};
