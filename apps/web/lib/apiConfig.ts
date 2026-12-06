// lib/apiConfig.ts
// Single source of truth for the ForgeUI backend origin across REST, SSE, and Vite preview iframes.
// Accepts either a bare origin (https://api.example.com) or a /api/v1 URL and normalizes cleanly.

const rawOrigin = (
  process.env.NEXT_PUBLIC_API_ORIGIN ||
  process.env.NEXT_PUBLIC_API_URL ||
  'http://localhost:8000'
)
  .trim()
  .replace(/\/+$/, '')
  .replace(/\/api\/v1$/i, '');

export const API_ORIGIN = rawOrigin || 'http://localhost:8000';
export const API_BASE = `${API_ORIGIN}/api/v1`;
