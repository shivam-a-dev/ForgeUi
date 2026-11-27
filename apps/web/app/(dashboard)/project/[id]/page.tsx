// app/project/[id]/page.tsx
import { createSupabaseServerClient } from '@/lib/supabase/server';
import { notFound } from 'next/navigation';
import ChatWorkspace from '@/components/chat/ChatWorkspace';

export default async function ProjectWorkspace({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const supabase = await createSupabaseServerClient();
  
  // Fetch project data on the server (zero JS sent to client)
  const { data: project } = await supabase
    .from('projects')
    .select('*')
    .eq('id', id)
    .single();

  if (!project) {
    notFound();
  }

  // Pass the initial data to the Client Component
  return <ChatWorkspace projectId={project.id} projectTitle={project.title} />;
}