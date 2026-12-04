// app/project/[id]/page.tsx
import { createSupabaseServerClient } from '@/lib/supabase/server';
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

  // Fetch project owned by the authenticated user (enforced by both query & Supabase RLS)
  const { data: project } = await supabase
    .from('projects')
    .select('*')
    .eq('id', id)
    .eq('owner_id', user.id)
    .single();

  if (!project) {
    notFound();
  }

  // Pass the initial data to the Client Component
  return <ChatWorkspace projectId={project.id} projectTitle={project.title} />;
}