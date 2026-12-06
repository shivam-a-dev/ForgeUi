-- Migration 004: Per-user Beta build quota (3 successful builds for Standard, unlimited for Pro/Admin)

BEGIN;

ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS builds_used INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS build_limit INTEGER NOT NULL DEFAULT 3;

CREATE OR REPLACE FUNCTION public.increment_builds_used(p_user_id UUID)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    new_count INTEGER;
BEGIN
    UPDATE public.profiles
    SET builds_used = COALESCE(builds_used, 0) + 1,
        updated_at = NOW()
    WHERE id = p_user_id
    RETURNING builds_used INTO new_count;

    RETURN COALESCE(new_count, 0);
END;
$$;

COMMIT;
