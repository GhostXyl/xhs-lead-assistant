export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(status: number, body: any) {
    super(body?.error?.message || "请求失败");
    this.status = status;
    this.code = body?.error?.code || "REQUEST_FAILED";
    this.details = body?.error?.details;
  }
}

export function readCookie(name: string) {
  const prefix = `${name}=`;
  const item = document.cookie.split("; ").find((value) => value.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && !path.endsWith("/auth/login") && !path.startsWith("/api/public")) {
    headers.set("X-CSRF-Token", readCookie("ai_sales_csrf"));
  }
  if (options.body && typeof options.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...options, method, headers, credentials: "same-origin" });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && !path.endsWith("/auth/login")) window.dispatchEvent(new Event("auth-expired"));
    throw new ApiError(response.status, body);
  }
  return body as T;
}

export const get = <T>(path: string) => api<T>(path);
export const post = <T>(path: string, body?: unknown, headers: Record<string, string> = {}) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body), headers });
export const patch = <T>(path: string, body: unknown) => api<T>(path, { method: "PATCH", body: JSON.stringify(body) });
export const put = <T>(path: string, body: unknown) => api<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const upload = <T>(path: string, data: FormData) => api<T>(path, { method: "POST", body: data });
export const idempotency = () => ({ "Idempotency-Key": crypto.randomUUID() });
