/** Own authenticated and deliberately credential-free Field Capture JSON transport. */

import { fieldCaptureToken } from "./authClient";

type FieldCaptureMethod = "DELETE" | "GET" | "PATCH" | "POST";

/** Decode one API response and retain its caller-visible error-detail contract. */
async function responseJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(typeof payload?.detail === "string" ? payload.detail : "Request failed.");
  }
  return (await response.json()) as T;
}

/** Send one protected request with a fresh short-lived field-capture token. */
export async function fieldCaptureJson<T>(
  path: string,
  body: object,
  method: FieldCaptureMethod = "POST",
): Promise<T> {
  const token = await fieldCaptureToken();
  const response = await fetch(`/field-capture-api/v1${path}`, {
    body: method === "GET" ? undefined : JSON.stringify(body),
    headers: {
      Authorization: `Bearer ${token}`,
      ...(method === "GET" ? {} : { "Content-Type": "application/json" }),
    },
    method,
  });
  return responseJson<T>(response);
}

/** Read deliberately public Scout data without cookies or an identity token. */
export async function publicFieldCaptureJson<T>(path: string): Promise<T> {
  const response = await fetch(`/field-capture-api/v1/public${path}`, {
    credentials: "omit",
    method: "GET",
  });
  return responseJson<T>(response);
}
