import assert from "node:assert/strict";
import test from "node:test";

import { coreOAuthCallbackUrl, registeredOAuthCallbackUrl } from "../src/oauth_callback.js";

const baseURL = "https://map-ihv-cenic.nrp-nautilus.io";

test("keeps the externally registered CILogon callback stable", () => {
  assert.equal(
    registeredOAuthCallbackUrl(baseURL, "cilogon"),
    `${baseURL}/api/auth/oauth2/callback/cilogon`,
  );
});

test("redirects the registered callback to Better Auth's core route", () => {
  assert.equal(
    coreOAuthCallbackUrl(
      "http://map-better-auth:3000/api/auth/oauth2/callback/cilogon?code=one&state=two",
      baseURL,
    ),
    `${baseURL}/api/auth/callback/cilogon?code=one&state=two`,
  );
});

test("rejects callback paths that are outside the registered route", () => {
  assert.throws(
    () => coreOAuthCallbackUrl(`${baseURL}/api/auth/callback/cilogon`, baseURL),
    /unexpected OAuth callback path/i,
  );
});
