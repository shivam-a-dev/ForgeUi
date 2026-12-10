-- Migration 005: Project Sharing (Public View-Only Links + Role-Based Collaborators)

BEGIN;

-- 1. Public view-only share link fields on public.projects
ALTER TABLE public.projects
    ADD COLUMN IF NOT EXISTS public_share_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS public_share_token TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_projects_public_share_token
    ON public.projects (public_share_token)
    WHERE public_share_token IS NOT NULL;

-- 2. Collaborators table (email-based invites with automatic account linking)
CREATE TABLE IF NOT EXISTS public.project_collaborators (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    role TEXT NOT NULL DEFAULT 'viewer' CHECK (role IN ('editor', 'viewer')),
    invited_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_project_collaborators_project_email
    ON public.project_collaborators (project_id, lower(email));

CREATE INDEX IF NOT EXISTS idx_project_collaborators_user_id
    ON public.project_collaborators (user_id)
    WHERE user_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_project_collaborators_email_lower
    ON public.project_collaborators (lower(email));

-- 3. Row-Level Security policies for project_collaborators
ALTER TABLE public.project_collaborators ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owners and collaborators can view memberships" ON public.project_collaborators;
CREATE POLICY "Owners and collaborators can view memberships"
    ON public.project_collaborators FOR SELECT
    TO authenticated
    USING (
        user_id = auth.uid()
        OR lower(email) = lower(COALESCE(auth.jwt() ->> 'email', ''))
        OR EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = project_collaborators.project_id
              AND p.owner_id = auth.uid()
        )
    );

-- Helper function (SECURITY DEFINER avoids circular RLS recursion between projects and project_collaborators)
CREATE OR REPLACE FUNCTION public.is_project_collaborator(p_project_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
SECURITY DEFINER
STABLE
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.project_collaborators pc
        WHERE pc.project_id = p_project_id
          AND (
              pc.user_id = auth.uid()
              OR lower(pc.email) = lower(COALESCE(auth.jwt() ->> 'email', ''))
          )
    );
$$;

-- Allow both project owners and invited collaborators to read shared projects
DROP POLICY IF EXISTS "Users can select own projects" ON public.projects;
CREATE POLICY "Users can select own projects"
    ON public.projects FOR SELECT
    TO authenticated
    USING (
        owner_id = auth.uid()
        OR public.is_project_collaborator(id)
    );

DROP POLICY IF EXISTS "Owners can manage project collaborators" ON public.project_collaborators;
CREATE POLICY "Owners can manage project collaborators"
    ON public.project_collaborators FOR ALL
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = project_collaborators.project_id
              AND p.owner_id = auth.uid()
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.projects p
            WHERE p.id = project_collaborators.project_id
              AND p.owner_id = auth.uid()
        )
    );

COMMIT;
