/** The crops the API scores (`terratrix_scoring.types.Crop`). */
export const CROPS = [
  { value: "maize", label: "Maize" },
  { value: "rice", label: "Rice (rainfed lowland)" },
  { value: "sorghum", label: "Sorghum" },
  { value: "cassava", label: "Cassava" },
  { value: "yam", label: "Yam" },
  { value: "cowpea", label: "Cowpea" },
] as const;

export type CropValue = (typeof CROPS)[number]["value"];

export const isCrop = (value: string): value is CropValue => CROPS.some((c) => c.value === value);

export const cropLabel = (value: string): string => CROPS.find((c) => c.value === value)?.label ?? value;
