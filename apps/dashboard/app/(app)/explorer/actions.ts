"use server";

import { apiRequest } from "@/lib/api/server";
import type { RiskReport } from "@/lib/api/types";
import { isCrop } from "@/lib/crops";
import { accessToken } from "@/lib/auth/session";

export type ScoreState = {
  report?: RiskReport;
  error?: string;
  /** What was submitted, so the form keeps it after an error. */
  values?: { latitude: string; longitude: string; crop: string };
};

const MESSAGES: Record<string, string> = {
  location_out_of_coverage: "That location is outside the current coverage area (Nigeria). Pick a point on the map inside the country.",
  season_not_available: "Scores for this crop are not published yet. Try maize.",
  quota_exceeded: "Your organization has used this month's report quota.",
  insufficient_scope: "Your role cannot create reports.",
};

export async function scoreLocation(_: ScoreState, form: FormData): Promise<ScoreState> {
  const values = {
    latitude: String(form.get("latitude") ?? "").trim(),
    longitude: String(form.get("longitude") ?? "").trim(),
    crop: String(form.get("crop") ?? "maize"),
  };
  const latitude = Number(values.latitude);
  const longitude = Number(values.longitude);
  if (values.latitude === "" || values.longitude === "" || !Number.isFinite(latitude) || !Number.isFinite(longitude)) {
    return { values, error: "Enter a latitude and a longitude, or click the map." };
  }
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
    return { values, error: "Latitude is between -90 and 90 and longitude between -180 and 180." };
  }
  if (!isCrop(values.crop)) return { values, error: "Choose one of the listed crops." };

  const token = await accessToken();
  if (!token) return { values, error: "Your session has expired. Sign in again." };

  const result = await apiRequest<{ data: RiskReport }>("/api/v1/risk-report", {
    accessToken: token,
    body: { latitude, longitude, crop_type: values.crop },
  });
  if (!result.ok) {
    return { values, error: MESSAGES[result.problem.error_code] ?? result.problem.detail };
  }
  return { values, report: result.data.data };
}
