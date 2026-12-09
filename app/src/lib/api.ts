const API_URL = import.meta.env.VITE_API_URL ?? "";

export interface ModelProperty {
  name: string;
  unit: string;
}

export interface ModelInfo {
  id: string;
  name: string;
  display_name: string;
  description: string;
  properties: ModelProperty[];
}

export interface PredictionOut {
  property: string;
  value: number;
  unit: string;
  uncertainty: number | null;
  model_id: string;
}

export interface MoleculeResult {
  smiles: string;
  predictions: PredictionOut[];
  error: string | null;
}

export interface PredictResponse {
  results: MoleculeResult[];
}

async function fetchJson<T>(
  path: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_URL}${path}`, {
      ...init,
      signal: controller.signal,
    });
    if (!res.ok) {
      throw new Error(`${path} failed: HTTP ${res.status}`);
    }
    return (await res.json()) as T;
  } finally {
    clearTimeout(timeout);
  }
}

export function getModels(): Promise<ModelInfo[]> {
  return fetchJson<ModelInfo[]>("/models", {}, 5_000);
}

export function validateSmiles(
  smiles: string,
): Promise<{ valid: boolean; error?: string }> {
  return fetchJson(`/validate?smiles=${encodeURIComponent(smiles)}`, {}, 5_000);
}

export function predict(smiles: string, modelIds: string[]): Promise<PredictResponse> {
  return fetchJson<PredictResponse>(
    "/predict",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ smiles: [smiles], model_ids: modelIds }),
    },

    120_000,
  );
}
