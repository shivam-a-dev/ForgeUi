// app/(dashboard)/studio/page.tsx
'use client';

import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { useProjects, useCreateProjectMutation } from '@/hooks/useProjects';
import { Plus, Layout } from 'lucide-react';
import ProjectSidebar from '@/components/projects/ProjectSidebar';
import { CommonResizable } from '@/components/ui/common-resizable';
import { ForgeLoader } from '@/components/ui/forge-loader';
import { ForgeLogo } from '@/components/ui/forge-logo';

export default function StudioHome() {
  const { data: projects = [], isLoading: loading } = useProjects();
  const createProjectMutation = useCreateProjectMutation();
  const router = useRouter();

  const handleNewProject = async () => {
    try {
      const newProject = await createProjectMutation.mutateAsync();
      router.push(`/project/${newProject.project_id}`);
    } catch (error) {
      console.error("Failed to create project:", error);
    }
  };

  return (
    <div className="h-screen w-full bg-[#090B10] text-[#F8FAFC] overflow-hidden select-none">
      <CommonResizable
        direction="horizontal"
        autoSaveId="forge-dashboard-layout-v2"
        panels={[
          {
            id: 'sidebar',
            defaultSize: '18%',
            minSize: '12%',
            maxSize: '30%',
            collapsible: true,
            children: <ProjectSidebar className="border-r-0" />,
          },
          {
            id: 'dashboard-content',
            defaultSize: '82%',
            children: (
              <div className="w-full h-full flex flex-col p-8 overflow-y-auto bg-[#090B10] bg-drafting-grid">
                {/* Header */}
                <div className="flex items-center justify-between mb-8">
                  <div>
                    <h1 className="text-2xl font-heading font-bold text-white tracking-tight">Studio Canvases</h1>
                    <p className="text-xs text-neutral-400 mt-1">Autonomous generative interface workspaces</p>
                  </div>
                  <Button onClick={handleNewProject} variant="electric" className="rounded-xl shadow-md cursor-pointer">
                    <Plus size={16} className="mr-1.5 stroke-[2.5]" />
                    New Canvas Project
                  </Button>
                </div>

                {/* Loading State with ForgeLoader */}
                {loading && (
                  <div className="flex-1 flex items-center justify-center min-h-[360px]">
                    <ForgeLoader
                      label="Loading Studio Canvases..."
                      sublabel="Connecting to Tactile Midnight Studio..."
                      size="lg"
                      showSteps={true}
                    />
                  </div>
                )}

                {/* Empty State */}
                {!loading && projects.length === 0 && (
                  <div className="flex flex-col items-center justify-center mt-20 text-center space-y-4">
                    <div className="mb-2">
                      <ForgeLogo size={56} glow={true} />
                    </div>
                    <h2 className="text-lg font-heading font-semibold text-white">No canvases created yet</h2>
                    <p className="text-xs text-neutral-400 max-w-xs leading-relaxed">
                      Start building your first tactile AI-generated web application prototype.
                    </p>
                    <Button onClick={handleNewProject} variant="electric" className="rounded-xl shadow-md cursor-pointer">
                      <Plus size={16} className="mr-1.5 stroke-[2.5]" />
                      New Canvas Project
                    </Button>
                  </div>
                )}

                {/* Project Grid */}
                {!loading && projects.length > 0 && (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
                    {projects.map((project) => (
                      <Link 
                        key={project.project_id} 
                        href={`/project/${project.project_id}`}
                        prefetch={false}
                        className="group block p-5 bg-[#0E121A] hover:bg-[#151A24] rounded-2xl border border-white/[0.07] hover:border-cyan-500/35 transition-all shadow-md hover:shadow-[0_4px_20px_rgba(6,182,212,0.12)] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] cursor-pointer"
                      >
                        <div className="flex items-center gap-3 mb-3">
                          <div className="w-9 h-9 rounded-xl bg-[#151A24] border border-white/[0.08] flex items-center justify-center group-hover:border-cyan-500/30 transition-colors">
                            <Layout size={18} className="text-cyan-400 group-hover:scale-105 transition-transform" />
                          </div>
                          <h3 className="font-heading font-semibold text-white text-sm truncate tracking-tight group-hover:text-cyan-300 transition-colors">
                            {project.title}
                          </h3>
                        </div>
                        <div className="flex items-center justify-between text-[11px] font-mono text-neutral-500 border-t border-white/[0.05] pt-3">
                          <span>{project.created_at ? new Date(project.created_at).toLocaleDateString() : 'Recently active'}</span>
                          <span className="text-indigo-400 opacity-0 group-hover:opacity-100 transition-opacity">Open Canvas →</span>
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}
