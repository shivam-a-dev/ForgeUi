// app/project/[id]/page.tsx
import { createSupabaseServerClient } from '@/lib/supabase/server';
import { API_BASE } from '@/lib/apiConfig';
import { notFound, redirect } from 'next/navigation';
import ChatWorkspace from '@/components/chat/ChatWorkspace';

export default async function ProjectWorkspace({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect(`/login?next=${encodeURIComponent(`/project/${id}`)}`);
  }

  // Fetch project accessible to owner or invited collaborator (enforced by Supabase RLS)
  let { data: project } = await supabase
    .from('projects')
    .select('id, title')
    .eq('id', id)
    .maybeSingle();

  // Fallback to backend RBAC endpoint (also auto-links email-invited collaborators on first visit)
  if (!project) {
    try {
      const {
        data: { session },
      } = await supabase.auth.getSession();
      if (session?.access_token) {
        const res = await fetch(`${API_BASE}/projects/${encodeURIComponent(id)}`, {
          headers: { Authorization: `Bearer ${session.access_token}` },
          cache: 'no-store',
        });
        if (res.ok) {
          const data = await res.json();
          if (data?.id || data?.project_id) {
            project = {
              id: data.id || data.project_id,
              title: data.title || 'Untitled Project',
            };
          }
        }
      }
    } catch {
      // Fall through to notFound()
    }
  }

  if (!project) {
    notFound();
  }

  return <ChatWorkspace projectId={project.id} projectTitle={project.title} />;
}
