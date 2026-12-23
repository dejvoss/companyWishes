/** Same-origin API client (the Worker proxies /api/* to the backend). */

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export function tokenFromPath(pathname = location.pathname) {
  return decodeURIComponent(pathname.split("/").filter(Boolean).pop() || "");
}

export function createApi(token) {
  const base = `/api/r/${encodeURIComponent(token)}`;

  async function request(path, { method = "GET", body, keepalive = false } = {}) {
    const response = await fetch(`${base}${path}`, {
      method,
      credentials: "omit",
      keepalive,
      headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = response.status === 204 ? null : await response.json().catch(() => null);
    if (!response.ok) {
      const detail = typeof data?.detail === "string" ? data.detail : "";
      throw new ApiError(detail, response.status);
    }
    return data;
  }

  return {
    open: () => request("/open", { method: "POST", keepalive: true }),
    sign: (payload) => request("/sign", { method: "POST", body: payload }),
    select: (payload) => request("/select", { method: "POST", body: payload }),
  };
}
