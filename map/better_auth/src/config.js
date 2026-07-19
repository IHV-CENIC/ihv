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

function requiredPort(name) {
  const value = Number(required(name));
  if (!Number.isInteger(value) || value < 1 || value > 65535) {
    throw new Error(`${name} must be an integer between 1 and 65535`);
  }
  return value;
}

function requiredBoolean(name) {
  const value = required(name);
  if (value !== "true" && value !== "false") {
    throw new Error(`${name} must be true or false`);
  }
  return value === "true";
}

export const config = {
  baseURL: required("BETTER_AUTH_URL").replace(/\/$/, ""),
  allowedEmailDomains: splitOrigins(
    process.env.BETTER_AUTH_ALLOWED_EMAIL_DOMAINS || "sonoma.edu,ucsd.edu,ucr.edu",
  ),
  cilogonClientId: required("BETTER_AUTH_CILOGON_CLIENT_ID"),
  cilogonClientSecret: required("BETTER_AUTH_CILOGON_CLIENT_SECRET"),
  secret: requiredSecret("BETTER_AUTH_SECRET"),
  smtp: {
    from: required("BETTER_AUTH_EMAIL_FROM"),
    host: required("BETTER_AUTH_SMTP_HOST"),
    password: required("BETTER_AUTH_SMTP_PASSWORD"),
    port: requiredPort("BETTER_AUTH_SMTP_PORT"),
    secure: requiredBoolean("BETTER_AUTH_SMTP_SECURE"),
    user: required("BETTER_AUTH_SMTP_USER"),
  },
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
