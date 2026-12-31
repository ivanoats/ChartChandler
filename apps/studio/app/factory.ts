// Server-side only. Check the raw setting before URL parsing can normalize aliases,
// credentials, paths or malformed hosts. Never derive the API from a browser header.
export function factoryOrigin(): string {
  const address = process.env.CHART_CHANDLER_API_URL ?? "http://127.0.0.1:8000";
  const match = /^http:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?::([1-9]\d{0,4}))?\/?$/.exec(address);
  if (!match || Number(match[1]) > 65535) {
    throw new Error("CHART_CHANDLER_API_URL must be a loopback HTTP origin.");
  }
  return new URL(address).origin;
}

export function factoryUrl(path: string): string {
  return factoryOrigin() + "/v1/" + path;
}
