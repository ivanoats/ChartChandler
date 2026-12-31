export function stopPosition(value: unknown): [number, number] | null {
  if (!Array.isArray(value)) return null;
  const [lon, lat] = value;
  if (!Number.isFinite(lon) || Math.abs(lon) > 180 || !Number.isFinite(lat) || Math.abs(lat) > 90) {
    return null;
  }
  return [lon, lat];
}

// GeoJSON stores longitude first. Readers see latitude first, with no hemisphere on an axis.
export function formatCoordinates(longitude: unknown, latitude: unknown): string {
  const position = stopPosition([longitude, latitude]);
  if (!position) return "Coordinates unavailable";
  const [lon, lat] = position;
  const northSouth = Math.abs(lat).toFixed(3) + "°" + (lat === 0 ? "" : lat < 0 ? " S" : " N");
  const eastWest = Math.abs(lon).toFixed(3) + "°" + (lon === 0 ? "" : lon < 0 ? " W" : " E");
  return northSouth + "   " + eastWest;
}
