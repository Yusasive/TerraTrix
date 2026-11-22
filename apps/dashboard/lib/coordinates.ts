/** "12.0, 8.52", "12.0 8.52" or "12.0;8.52" -> numbers. Returns null for anything else (place names included). */
export function parseCoordinates(text: string): { latitude: number; longitude: number } | null {
  const m = /^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,; ]\s*(-?\d{1,3}(?:\.\d+)?)\s*$/.exec(text);
  if (!m) return null;
  const latitude = Number(m[1]);
  const longitude = Number(m[2]);
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null;
  return { latitude, longitude };
}

// A box around Nigeria. Only a hint before submitting: the API decides what is covered.
export const inNigeria = (latitude: number, longitude: number): boolean =>
  latitude >= 4.0 && latitude <= 14.0 && longitude >= 2.6 && longitude <= 14.8;
