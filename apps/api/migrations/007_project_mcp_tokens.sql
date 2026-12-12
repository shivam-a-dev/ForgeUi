-- Migration 007: Scoped Project MCP Export Token Nonce
-- Allows instant rotation/revocation of per-project read-only MCP access tokens.

BEGIN;

ALTER TABLE public.projects
    ADD COLUMN IF NOT EXISTS mcp_token_nonce TEXT;

COMMIT;
