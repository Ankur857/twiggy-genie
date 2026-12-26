export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

const TOKEN_KEY = "twiggy_genie_access_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  code: string;
  alternatives: Array<Record<string, unknown>>;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    alternatives: Array<Record<string, unknown>> = []
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.alternatives = alternatives;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { auth?: boolean } = {}
): Promise<T> {
  const { auth = true, headers: customHeaders, ...rest } = options;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(customHeaders as Record<string, string> | undefined),
  };

  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
  }

  const resp = await fetch(`${API_URL}${path}`, {
    ...rest,
    headers,
    cache: "no-store",
  });

  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    let code = "HTTP_ERROR";
    let alternatives: Array<Record<string, unknown>> = [];
    try {
      const data = await resp.json();
      if (typeof data?.detail === "string") {
        message = data.detail;
      } else if (data?.detail && typeof data.detail === "object") {
        message = data.detail.message || message;
        code = data.detail.code || code;
        if (Array.isArray(data.detail.alternatives)) {
          alternatives = data.detail.alternatives;
        }
      }
    } catch {
      // Fallback to status text
      message = resp.statusText || message;
    }
    throw new ApiError(message, resp.status, code, alternatives);
  }

  return (await resp.json()) as T;
}

export function generateIdempotencyKey(prefix = "web"): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}
