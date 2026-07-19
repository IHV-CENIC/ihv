import { Pool } from "pg";

function required(name) {
  const value = process.env[name]?.trim();
  if (!value) throw new Error(`${name} is required`);
  return value;
}

function requiredSecret(name) {
  const value = required(name);
  if (value.length < 32) throw new Error(`${name} must be at least 32 characters`);
  return value;
}

function splitOrigins(value) {
  return value
    .split(",")
    .map((origin) => origin.trim())
    .filter(Boolean);
}

export const config = {
  baseURL: required("BETTER_AUTH_URL").replace(/\/$/, ""),
  allowedEmailDomains: splitOrigins(
    process.env.BETTER_AUTH_ALLOWED_EMAIL_DOMAINS || "sonoma.edu,ucsd.edu,ucr.edu",
  ),
  cilogonClientId: required("BETTER_AUTH_CILOGON_CLIENT_ID"),
  cilogonClientSecret: required("BETTER_AUTH_CILOGON_CLIENT_SECRET"),
  secret: requiredSecret("BETTER_AUTH_SECRET"),
  trustedOrigins: splitOrigins(
    process.env.BETTER_AUTH_TRUSTED_ORIGINS || required("BETTER_AUTH_URL"),
  ),
};

export const pool = new Pool({
  database: required("POSTGRES_DB"),
  host: required("POSTGRES_HOST"),
  options: "-c search_path=auth",
  password: required("POSTGRES_PASSWORD"),
  port: Number(process.env.PGPORT || "5432"),
  user: required("POSTGRES_USER"),
});
