import assert from "node:assert/strict";
import test from "node:test";

import { brokerActionUrl } from "../src/email_url.js";

const baseURL = "https://map-ihv-cenic.nrp-nautilus.io";

test("keeps Better Auth email actions at the public proxy path", () => {
  assert.equal(
    brokerActionUrl(`${baseURL}/api/auth/verify-email?token=one`, baseURL),
    `${baseURL}/api/auth/verify-email?token=one`,
  );
});

test("collapses a repeated public proxy path from a Better Auth action", () => {
  assert.equal(
    brokerActionUrl(`${baseURL}/api/auth/api/auth/verify-email?token=one`, baseURL),
    `${baseURL}/api/auth/verify-email?token=one`,
  );
});

test("prefixes an unproxied email action exactly once", () => {
  assert.equal(
    brokerActionUrl(`${baseURL}/verify-email?token=one`, baseURL),
    `${baseURL}/api/auth/verify-email?token=one`,
  );
});

test("rejects email actions for an unexpected origin", () => {
  assert.throws(
    () => brokerActionUrl("https://invalid.example/verify-email?token=one", baseURL),
    /unexpected origin/,
  );
});
