// lib/previewStore.ts
/**
 * Server-side in-memory store for preview sessions.
 *
 * The backend POSTs { files, dependencies } → gets a previewId.
 * The preview page GETs the stored data by previewId.
 * Sessions auto-expire after TTL_MS to prevent memory leaks.
 */

export interface PreviewSession {
  files: Record<string, string>;
  dependencies: Record<string, string>;
  createdAt: number;
}

declare global {
  // eslint-disable-next-line no-var
  var __forge_preview_store__: Map<string, PreviewSession> | undefined;
}

const TTL_MS = 24 * 60 * 60 * 1000; // 24 hours

const store: Map<string, PreviewSession> =
  globalThis.__forge_preview_store__ ?? (globalThis.__forge_preview_store__ = new Map());

/**
 * Store a preview session and return its ID.
 */
export function createPreview(
  previewId: string,
  files: Record<string, string>,
  dependencies: Record<string, string> = {}
): void {
  // Clean up expired entries on every write
  cleanupExpired();
  store.set(previewId, { files, dependencies, createdAt: Date.now() });
}

/**
 * Retrieve a preview session by ID. Returns null if not found or expired.
 */
export function getPreview(previewId: string): PreviewSession | null {
  const session = store.get(previewId);
  if (!session) return null;
  if (Date.now() - session.createdAt > TTL_MS) {
    store.delete(previewId);
    return null;
  }
  return session;
}

/**
 * Remove all sessions older than TTL_MS.
 */
export function cleanupExpired(): void {
  const now = Date.now();
  for (const [id, session] of store) {
    if (now - session.createdAt > TTL_MS) {
      store.delete(id);
    }
  }
}
