import { betterAuth } from "better-auth";
import { admin, genericOAuth, jwt } from "better-auth/plugins";

import { config, pool } from "./config.js";
import { sendPasswordResetEmail, sendVerificationEmail } from "./email.js";
import { registeredOAuthCallbackUrl } from "./oauth_callback.js";

function mapCilogonProfile(profile) {
  const email = typeof profile.email === "string" ? profile.email.trim().toLowerCase() : "";
  const domain = email.split("@").at(-1);
  if (!email || !domain || !config.allowedEmailDomains.includes(domain)) {
    throw new Error("Your CILogon account is not authorized for the IHV field workspace.");
  }
  return {
    email,
    emailVerified: true,
    name: typeof profile.name === "string" && profile.name.trim() ? profile.name : email,
  };
}

export const auth = betterAuth({
  advanced: {
    ipAddress: {
      trustedProxies: ["10.0.0.0/8"],
    },
  },
  basePath: "/api/auth",
  baseURL: config.baseURL,
  database: pool,
  emailAndPassword: {
    enabled: true,
    minPasswordLength: 8,
    requireEmailVerification: true,
    revokeSessionsOnPasswordReset: true,
    sendResetPassword: sendPasswordResetEmail,
  },
  emailVerification: {
    sendOnSignIn: true,
    sendOnSignUp: true,
    sendVerificationEmail,
  },
  plugins: [
    admin(),
    genericOAuth({
      config: [
        {
          authorizationUrlParams: {
            idphint:
              "https://login.sonoma.edu/shibboleth,urn:mace:incommon:ucsd.edu,urn:mace:incommon:ucr.edu",
          },
          clientId: config.cilogonClientId,
          clientSecret: config.cilogonClientSecret,
          discoveryUrl: "https://cilogon.org/.well-known/openid-configuration",
          pkce: true,
          providerId: "cilogon",
          redirectURI: registeredOAuthCallbackUrl(config.baseURL, "cilogon"),
          scopes: ["openid", "profile", "email"],
          mapProfileToUser: mapCilogonProfile,
        },
      ],
    }),
    jwt({
      jwt: {
        audience: "field-capture-api",
        issuer: config.baseURL,
      },
    }),
  ],
  secret: config.secret,
  trustedOrigins: config.trustedOrigins,
});
