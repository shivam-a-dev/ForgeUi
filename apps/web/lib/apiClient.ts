import { createSupabaseBrowserClient } from './supabase/client'


// lib/apiClient.ts
const API_BASE = "http://localhost:8000/api/v1";


// In a real app, this would come from Supabase Auth (e.g., supabase.auth.getSession())
// For now, we simulate retrieving a token from local storage.
export async function getAuthToken(): Promise<string | null> {
  const supabase = createSupabaseBrowserClient()
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token || null
}


export async function apiClient<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = await getAuthToken();
  
  // Inject Auth Headers
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });

    // Global Error & Redirect Handling
    if (!response.ok) {
      if (response.status === 401 || response.status === 403) {
        // Token expired or invalid. Wipe it and redirect to login.
        if (typeof window !== "undefined") {
          localStorage.removeItem("auth_token");
          window.location.href = "/login"; 
        }
        throw new Error("Session expired. Please log in again.");
      }
      
      // Attempt to parse backend error detail (FastAPI usually returns { "detail": "..." })
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || `API Error: ${response.status} ${response.statusText}`);
    }

    // Handle No Content (for DELETE or 204 responses)
    if (response.status === 204) return null as T;
    
    return await response.json();
  } catch (error: unknown) {
    console.error(`[apiClient Error] ${options.method || 'GET'} ${path}:`, error);
    const message = error instanceof Error ? error.message : String(error);
    throw new Error(message);
  }
}