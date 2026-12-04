-- Migration 001: User ownership on projects, user profiles with admin role, and strict RLS
-- Admin email: shivamarise68@gmail.com

BEGIN;

-- 1. Create public.profiles table synced with auth.users
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    full_name TEXT,
    avatar_url TEXT,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_email_lower ON public.profiles (lower(email));

-- Trigger function to automatically create/update a profile on user signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    user_email TEXT;
    assigned_role TEXT;
BEGIN
    user_email := COALESCE(NEW.email, '');
    assigned_role := CASE
        WHEN lower(user_email) = 'shivamarise68@gmail.com' THEN 'admin'
        ELSE 'user'
    END;

    INSERT INTO public.profiles (id, email, full_name, avatar_url, role)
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
        assigned_role
    )
    ON CONFLICT (id) DO UPDATE SET
        email = EXCLUDED.email,
        full_name = COALESCE(EXCLUDED.full_name, public.profiles.full_name),
        avatar_url = COALESCE(EXCLUDED.avatar_url, public.profiles.avatar_url),
        role = CASE
            WHEN lower(EXCLUDED.email) = 'shivamarise68@gmail.com' THEN 'admin'
            ELSE public.profiles.role
        END,
        updated_at = NOW();

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT OR UPDATE OF email, raw_user_meta_data ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- Backfill existing auth.users into public.profiles
INSERT INTO public.profiles (id, email, full_name, avatar_url, role)
SELECT
    u.id,
    COALESCE(u.email, ''),
    COALESCE(
        u.raw_user_meta_data ->> 'full_name',
        u.raw_user_meta_data ->> 'name',
        u.raw_user_meta_data ->> 'user_name',
        split_part(COALESCE(u.email, ''), '@', 1)
    ),
    COALESCE(
        u.raw_user_meta_data ->> 'avatar_url',
        u.raw_user_meta_data ->> 'picture'
    ),
    CASE
        WHEN lower(COALESCE(u.email, '')) = 'shivamarise68@gmail.com' THEN 'admin'
        ELSE 'user'
    END
FROM auth.users u
ON CONFLICT (id) DO UPDATE SET
    email = EXCLUDED.email,
    full_name = COALESCE(EXCLUDED.full_name, public.profiles.full_name),
    avatar_url = COALESCE(EXCLUDED.avatar_url, public.profiles.avatar_url),
    role = CASE
        WHEN lower(EXCLUDED.email) = 'shivamarise68@gmail.com' THEN 'admin'
        ELSE public.profiles.role
    END,
    updated_at = NOW();

-- 2. Add owner_id column to public.projects (NOT NULL after clearing old unowned data)
ALTER TABLE public.projects
    ADD COLUMN IF NOT EXISTS owner_id UUID REFERENCES auth.users(id) ON DELETE CASCADE;

ALTER TABLE public.projects
    ALTER COLUMN owner_id SET NOT NULL;

CREATE INDEX IF NOT EXISTS idx_projects_owner_created
    ON public.projects (owner_id, created_at DESC);

-- 3. Replace permissive dev RLS policies with strict per-user ownership policies
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.collections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.collection_files ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;

-- Drop old dev policies
DROP POLICY IF EXISTS "Allow all for dev" ON public.projects;
DROP POLICY IF EXISTS "Allow all for dev" ON public.messages;

-- Profiles policies
DROP POLICY IF EXISTS "Users can view own profile" ON public.profiles;
CREATE POLICY "Users can view own profile"
    ON public.profiles FOR SELECT
    TO authenticated
    USING (id = auth.uid());

DROP POLICY IF EXISTS "Users can update own profile" ON public.profiles;
CREATE POLICY "Users can update own profile"
    ON public.profiles FOR UPDATE
    TO authenticated
    USING (id = auth.uid())
    WITH CHECK (id = auth.uid());

-- Projects policies
DROP POLICY IF EXISTS "Users can select own projects" ON public.projects;
CREATE POLICY "Users can select own projects"
    ON public.projects FOR SELECT
    TO authenticated
    USING (owner_id = auth.uid());

DROP POLICY IF EXISTS "Users can insert own projects" ON public.projects;
CREATE POLICY "Users can insert own projects"
    ON public.projects FOR INSERT
    TO authenticated
    WITH CHECK (owner_id = auth.uid());

DROP POLICY IF EXISTS "Users can update own projects" ON public.projects;
CREATE POLICY "Users can update own projects"
    ON public.projects FOR UPDATE
    TO authenticated
    USING (owner_id = auth.uid())
    WITH CHECK (owner_id = auth.uid());

DROP POLICY IF EXISTS "Users can delete own projects" ON public.projects;
CREATE POLICY "Users can delete own projects"
    ON public.projects FOR DELETE
    TO authenticated
    USING (owner_id = auth.uid());

-- Messages policies
DROP POLICY IF EXISTS "Users can manage messages of own projects" ON public.messages;
CREATE POLICY "Users can manage messages of own projects"
    ON public.messages FOR ALL
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = messages.project_id AND p.owner_id = auth.uid()
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = messages.project_id AND p.owner_id = auth.uid()
        )
    );

-- Collections policies
DROP POLICY IF EXISTS "Users can manage collections of own projects" ON public.collections;
CREATE POLICY "Users can manage collections of own projects"
    ON public.collections FOR ALL
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = collections.project_id AND p.owner_id = auth.uid()
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = collections.project_id AND p.owner_id = auth.uid()
        )
    );

-- Collection files policies
DROP POLICY IF EXISTS "Users can manage collection_files of own projects" ON public.collection_files;
CREATE POLICY "Users can manage collection_files of own projects"
    ON public.collection_files FOR ALL
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = collection_files.project_id AND p.owner_id = auth.uid()
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = collection_files.project_id AND p.owner_id = auth.uid()
        )
    );

-- Documents policies
DROP POLICY IF EXISTS "Users can manage documents of own projects" ON public.documents;
CREATE POLICY "Users can manage documents of own projects"
    ON public.documents FOR ALL
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = documents.project_id AND p.owner_id = auth.uid()
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = documents.project_id AND p.owner_id = auth.uid()
        )
    );

COMMIT;
