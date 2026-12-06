-- Migration 003: Add required company_name field to pro_access_requests

BEGIN;

ALTER TABLE public.pro_access_requests
    ADD COLUMN IF NOT EXISTS company_name TEXT;

COMMIT;
