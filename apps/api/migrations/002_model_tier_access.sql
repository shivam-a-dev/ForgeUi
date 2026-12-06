-- Migration 002: Pro model tier gating & access request workflow
-- Supports user access requests, 1-click admin approval/revocation, and email pre-approval before first sign-in.

BEGIN;

-- 1. Add pro_access flag to public.profiles
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS pro_access BOOLEAN NOT NULL DEFAULT FALSE;

-- Grant admin(s) automatic pro_access
UPDATE public.profiles
SET pro_access = TRUE, updated_at = NOW()
WHERE role = 'admin' OR lower(email) = 'shivamarise68@gmail.com';

-- 2. Create public.pro_access_requests table
CREATE TABLE IF NOT EXISTS public.pro_access_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    full_name TEXT,
    note TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewed_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_pro_access_requests_email_lower
    ON public.pro_access_requests (lower(email));

CREATE INDEX IF NOT EXISTS idx_pro_access_requests_status_created
    ON public.pro_access_requests (status, created_at DESC);

-- 3. Update handle_new_user() trigger so pre-approved emails automatically receive pro_access on signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    user_email TEXT;
    assigned_role TEXT;
    has_preapproval BOOLEAN;
BEGIN
    user_email := COALESCE(NEW.email, '');
    assigned_role := CASE
        WHEN lower(user_email) = 'shivamarise68@gmail.com' THEN 'admin'
        ELSE 'user'
    END;

    SELECT EXISTS (
        SELECT 1 FROM public.pro_access_requests r
        WHERE lower(r.email) = lower(user_email) AND r.status = 'approved'
    ) INTO has_preapproval;

    INSERT INTO public.profiles (id, email, full_name, avatar_url, role, pro_access)
    VALUES (
        NEW.id,
        user_email,
        COALESCE(
            NEW.raw_user_meta_data ->> 'full_name',
            NEW.raw_user_meta_data ->> 'name',
            NEW.raw_user_meta_data ->> 'user_name',
            split_part(user_email, '@', 1)
        ),
        COALESCE(
            NEW.raw_user_meta_data ->> 'avatar_url',
            NEW.raw_user_meta_data ->> 'picture'
        ),
        assigned_role,
        (assigned_role = 'admin' OR has_preapproval)
    )
    ON CONFLICT (id) DO UPDATE SET
        email = EXCLUDED.email,
        full_name = COALESCE(EXCLUDED.full_name, public.profiles.full_name),
        avatar_url = COALESCE(EXCLUDED.avatar_url, public.profiles.avatar_url),
        role = CASE
            WHEN lower(EXCLUDED.email) = 'shivamarise68@gmail.com' THEN 'admin'
            ELSE public.profiles.role
        END,
        pro_access = CASE
            WHEN lower(EXCLUDED.email) = 'shivamarise68@gmail.com' OR has_preapproval THEN TRUE
            ELSE public.profiles.pro_access
        END,
        updated_at = NOW();

    -- Link any pre-existing access request row to the newly created auth user_id
    UPDATE public.pro_access_requests
    SET user_id = NEW.id, updated_at = NOW()
    WHERE lower(email) = lower(user_email) AND user_id IS NULL;

    RETURN NEW;
END;
$$;

-- 4. Enable RLS on pro_access_requests
ALTER TABLE public.pro_access_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own pro access request" ON public.pro_access_requests;
CREATE POLICY "Users can view own pro access request"
    ON public.pro_access_requests FOR SELECT
    TO authenticated
    USING (user_id = auth.uid());

DROP POLICY IF EXISTS "Users can insert own pro access request" ON public.pro_access_requests;
CREATE POLICY "Users can insert own pro access request"
    ON public.pro_access_requests FOR INSERT
    TO authenticated
    WITH CHECK (user_id = auth.uid() AND status = 'pending');

COMMIT;
