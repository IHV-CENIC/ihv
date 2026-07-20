/** Normalize an email-action URL for the public auth proxy exactly once. */
export function brokerActionUrl(url, baseURL) {
  const destination = new URL(url);
  if (destination.origin !== new URL(baseURL).origin) {
    throw new Error("Better Auth generated an email action URL for an unexpected origin.");
  }

  const authPath = "/api/auth";
  const repeatedAuthPath = `${authPath}${authPath}`;
  while (
    destination.pathname === repeatedAuthPath ||
    destination.pathname.startsWith(`${repeatedAuthPath}/`)
  ) {
    destination.pathname = destination.pathname.slice(authPath.length);
  }
  if (destination.pathname !== authPath && !destination.pathname.startsWith(`${authPath}/`)) {
    destination.pathname = `${authPath}${destination.pathname}`;
  }
  return destination.toString();
}
