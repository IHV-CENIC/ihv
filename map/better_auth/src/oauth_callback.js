const AUTH_BASE_PATH = "/api/auth";
const REGISTERED_CALLBACK_PREFIX = `${AUTH_BASE_PATH}/oauth2/callback/`;
const CORE_CALLBACK_PREFIX = `${AUTH_BASE_PATH}/callback/`;
const PROVIDER_ID_PATTERN = /^[a-z0-9-]+$/;

/** Build the OAuth callback URI already registered with an external identity provider. */
export function registeredOAuthCallbackUrl(baseURL, providerId) {
  if (!PROVIDER_ID_PATTERN.test(providerId)) throw new Error("Invalid OAuth provider ID");
  const callback = new URL(baseURL);
  callback.pathname = `${REGISTERED_CALLBACK_PREFIX}${providerId}`;
  callback.search = "";
  callback.hash = "";
  return callback.toString();
}

/** Rewrite a registered pre-1.7 callback onto Better Auth's current core callback route. */
export function coreOAuthCallbackUrl(requestURL, baseURL) {
  const request = new URL(requestURL);
  if (!request.pathname.startsWith(REGISTERED_CALLBACK_PREFIX)) {
    throw new Error("Unexpected OAuth callback path");
  }
  const providerId = request.pathname.slice(REGISTERED_CALLBACK_PREFIX.length);
  if (!PROVIDER_ID_PATTERN.test(providerId)) throw new Error("Invalid OAuth provider ID");
  const callback = new URL(baseURL);
  callback.pathname = `${CORE_CALLBACK_PREFIX}${providerId}`;
  callback.search = request.search;
  callback.hash = "";
  return callback.toString();
}
