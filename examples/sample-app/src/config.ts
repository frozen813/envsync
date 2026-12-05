export function apiBase(): string {
  return import.meta.env.VITE_API_URL ?? "http://localhost:8000";
}

export const mode = import.meta.env["VITE_MODE"] || "development";
