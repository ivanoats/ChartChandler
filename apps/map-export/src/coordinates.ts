// GeoJSON stores longitude first. Readers see latitude first, with no hemisphere on an axis.
export function formatCoordinates(lon: number, lat: number): string {
  const latitude = Math.abs(lat).toFixed(3) + "°" + (lat === 0 ? "" : lat < 0 ? " S" : " N");
  const longitude = Math.abs(lon).toFixed(3) + "°" + (lon === 0 ? "" : lon < 0 ? " W" : " E");
  return latitude + "   " + longitude;
}
