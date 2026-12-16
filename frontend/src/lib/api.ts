import type { ApiError, AuthPayload } from "./types";

const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:7777/api/v2"
).replace(/\/$/, "");
let accessToken = "";

export class ApiClientError extends Error {
  code: string;
  fields: Record<string, string[]>;
  status: number;
  constructor(
    message: string,
    code = "request_failed",
    status = 400,
    fields: Record<string, string[]> = {},
  ) {
    super(message);
    this.name = "ApiClientError";
    this.code = code;
    this.status = status;
    this.fields = fields;
  }
}

export const NETWORK_ERROR = "network_error";

/** fetch() itself failed: offline, DNS, the server not answering, CORS. */
function networkError() {
  return new ApiClientError(
    "Serverə qoşulmaq mümkün olmadı. İnternet bağlantınızı yoxlayıb yenidən cəhd edin.",
    NETWORK_ERROR,
    0,
  );
}

function fallbackMessage(status: number) {
  if (status >= 500)
    return "Serverdə xəta baş verdi. Bir az sonra yenidən cəhd edin.";
  if (status === 404) return "Axtarılan məlumat tapılmadı.";
  if (status === 403) return "Bu məlumata baxmaq üçün icazəniz yoxdur.";
  return "Sorğu uğursuz oldu.";
}

export function setAccessToken(token: string) {
  accessToken = token;
}
export function getAccessToken() {
  return accessToken;
}

function cookie(name: string) {
  if (typeof document === "undefined") return "";
  const row = document.cookie
    .split("; ")
    .find((item) => item.startsWith(`${name}=`));
  return row ? decodeURIComponent(row.split("=").slice(1).join("=")) : "";
}

export async function api<T>(
  path: string,
  init: RequestInit = {},
  retry = true,
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (
    ["POST", "PATCH", "PUT", "DELETE"].includes(
      (init.method || "GET").toUpperCase(),
    )
  ) {
    const csrf = cookie("innovation_csrf");
    if (csrf) headers.set("X-CSRFToken", csrf);
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch {
    throw networkError();
  }
  if (response.status === 401 && retry && !path.startsWith("/auth/")) {
    const refreshed = await refreshSession();
    if (refreshed) return api<T>(path, init, false);
  }
  const body = (await response.json().catch(() => ({}))) as T & ApiError;
  if (!response.ok)
    throw new ApiClientError(
      body.error?.message || fallbackMessage(response.status),
      body.error?.code,
      response.status,
      body.error?.fields,
    );
  return body as T;
}

export async function refreshSession(): Promise<AuthPayload | null> {
  if (!cookie("innovation_csrf")) {
    setAccessToken("");
    return null;
  }
  try {
    const result = await api<{ data: AuthPayload }>(
      "/auth/refresh/",
      { method: "POST", body: "{}" },
      false,
    );
    setAccessToken(result.data.access_token);
    return result.data;
  } catch {
    setAccessToken("");
    return null;
  }
}

export async function loginRequest(identifier: string, password: string) {
  const result = await api<{ data: AuthPayload }>(
    "/auth/login/",
    { method: "POST", body: JSON.stringify({ identifier, password }) },
    false,
  );
  setAccessToken(result.data.access_token);
  return result.data;
}

export async function logoutRequest() {
  try {
    await api("/auth/logout/", { method: "POST", body: "{}" }, false);
  } finally {
    setAccessToken("");
  }
}

export async function downloadFile(
  path: string,
  filename: string,
  retry = true,
) {
  const headers = new Headers();
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers,
      credentials: "include",
    });
  } catch {
    throw networkError();
  }
  if (response.status === 401 && retry && (await refreshSession())) {
    return downloadFile(path, filename, false);
  }
  if (!response.ok) {
    // the API explains refusals (e.g. a receipt for a draft) in its error body
    const body = (await response.json().catch(() => ({}))) as ApiError;
    throw new ApiClientError(
      body.error?.message || "Fayl endirilə bilmədi.",
      body.error?.code || "download_failed",
      response.status,
    );
  }
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}
