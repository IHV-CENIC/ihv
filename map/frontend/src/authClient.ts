import { createAuthClient } from "better-auth/react";
import { genericOAuthClient, jwtClient } from "better-auth/client/plugins";

export const authClient = createAuthClient({
  baseURL: window.location.origin,
  plugins: [genericOAuthClient(), jwtClient()],
});

export async function fieldCaptureToken(): Promise<string> {
  const response = await fetch("/api/auth/token", { credentials: "include" });
  if (!response.ok) throw new Error("Your sign-in session has expired. Please sign in again.");
  const payload = (await response.json()) as { token?: unknown };
  if (typeof payload.token !== "string" || !payload.token) {
    throw new Error("The authentication service did not issue a field-capture token.");
  }
  return payload.token;
}
