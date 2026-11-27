// components/projects/ProjectSidebar.tsx
'use client';

import { useRouter, useParams } from 'next/navigation';
import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useProjectStore } from '@/store/projectStore';
import { useGenerationStore } from '@/store/generationStore';
import {
  useProjects,
  useCreateProjectMutation,
  useRenameProjectMutation,
  useDeleteProjectMutation,
} from '@/hooks/useProjects';
import {
  SquarePen,
  Diamond,
  PanelLeftClose,
  Zap,
  Pencil,
  Trash2,
} from 'lucide-react';
import { Project, ProjectHistory } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { ForgeBrand } from '@/components/ui/forge-logo';
import { ScrollArea } from '@/components/ui/scroll-area';
import { ActionMenu } from '@/components/ui/action-menu';
import { CommonDialog } from '@/components/ui/common-dialog';
import { Input } from '@/components/ui/input';
import { Card } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { cn } from 'cn';

const createEmptyHistory = (projectId: string): ProjectHistory => ({
  project_id: projectId,
  events: [],
  files: [],
  chat_turns: [],
  status: 'idle',
  react_code: null,
  generated_files: null,
  generated_dependencies: null,
  screenshot_url: null,
  summary_message: null,
  suggestions: [],
});

interface ProjectSidebarProps {
  initialProjects?: Project[] | null;
  className?: string;
  onCollapse?: () => void;
  activeProjectId?: string;
  onSelectProject?: (projectId: string, projectTitle?: string) => void;
}

export default function ProjectSidebar({ 
  initialProjects, 
  className, 
  onCollapse,
  activeProjectId: propActiveProjectId,
  onSelectProject,
}: ProjectSidebarProps = {}) {
  const router = useRouter();
  const params = useParams();
  const routeProjectId = params?.id as string | undefined;
  const activeProjectId = propActiveProjectId ?? routeProjectId;
  const queryClient = useQueryClient();
  const storeProjects = useProjectStore((state) => state.projects);

  // TanStack Query hooks for fetching and mutations
  const { data: queryProjects } = useProjects(initialProjects);
  const createProjectMutation = useCreateProjectMutation();
  const renameProjectMutation = useRenameProjectMutation();
  const deleteProjectMutation = useDeleteProjectMutation();

  // Dialog selection states
  const [renamingProject, setRenamingProject] = useState<{ id: string; title: string } | null>(null);
  const [renameTitle, setRenameTitle] = useState('');
  const [deletingProject, setDeletingProject] = useState<{ id: string; title: string } | null>(null);

  // Combined reactive list: storeProjects has real-time title updates and optimistic additions
  const projects = storeProjects.length > 0 ? storeProjects : (queryProjects || []);

  const currentProject = projects.find(p => (p.project_id || p.id) === activeProjectId);
  const isNewActive = !activeProjectId || currentProject?.title === 'New Project';
  const recentProjects = projects.filter(p => p.title !== 'New Project');

  const seedEmptyHistory = (id: string) => {
    if (!queryClient.getQueryData(['project-history', id])) {
      queryClient.setQueryData(['project-history', id], createEmptyHistory(id));
    }
  };

  const handleNewProject = async () => {
    // If user is already on a pristine empty project titled "New Project", no need to re-create
    if (currentProject && currentProject.title === 'New Project') {
      const activeRun = useGenerationStore.getState().getRun(activeProjectId || '');
      if (!activeRun?.isGenerating && (!activeRun?.completedTurns || activeRun.completedTurns.length === 0) && !activeRun?.liveTurn) {
        return;
      }
    }

    try {
      const newProject = await createProjectMutation.mutateAsync();
      seedEmptyHistory(newProject.project_id);

      if (onSelectProject) {
        onSelectProject(newProject.project_id, newProject.title);
      } else {
        router.push(`/project/${newProject.project_id}`);
      }
    } catch (error) {
      console.error("Failed to create project:", error);
    }
  };

  const handleStartRename = (id: string, currentTitle: string) => {
    renameProjectMutation.reset();
    setRenamingProject({ id, title: currentTitle });
    setRenameTitle(currentTitle);
  };

  const handleConfirmRename = () => {
    if (!renamingProject || !renameTitle.trim() || renameProjectMutation.isPending) return;
    const targetId = renamingProject.id;
    const newTitle = renameTitle.trim();

    renameProjectMutation.mutate(
      { projectId: targetId, title: newTitle },
      {
        onSuccess: () => {
          setRenamingProject(null);
        },
      }
    );
  };

  const handleStartDelete = (id: string, currentTitle: string) => {
    deleteProjectMutation.reset();
    setDeletingProject({ id, title: currentTitle });
  };

  const handleConfirmDelete = () => {
    if (!deletingProject || deleteProjectMutation.isPending) return;
    const targetId = deletingProject.id;

    deleteProjectMutation.mutate(targetId, {
      onSuccess: () => {
        setDeletingProject(null);
        if (activeProjectId === targetId) {
          if (onSelectProject) {
            onSelectProject('', 'New Project');
          } else {
            router.push('/');
          }
        }
      },
    });
  };

  return (
    <aside className={cn("w-full bg-gradient-to-b from-[#090C12] via-[#080B10] to-[#06080D] border-r border-white/[0.07] flex flex-col h-full overflow-hidden select-none shadow-[4px_0_24px_rgba(0,0,0,0.5)]", className)}>
      {/* Studio Header & Brand Mark */}
      <div className="p-3.5 border-b border-white/[0.07] flex items-center justify-between bg-[#090C12]/90 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]">
        <ForgeBrand size={28} />
        {onCollapse && (
          <Tooltip title="Collapse sidebar" side="right">
            <Button
              type="button"
              variant="ghost"
              size="icon-xs"
              onClick={onCollapse}
              className="text-neutral-400 hover:text-white hover:bg-[#141824] size-7.5 rounded border border-transparent hover:border-white/[0.08] shadow-none hover:shadow-[0_2px_5px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.08)] transition-all cursor-pointer"
            >
              <PanelLeftClose size={16} />
            </Button>
          </Tooltip>
        )}
      </div>

      {/* Top Navigation: New Canvas Tab */}
      <div className="px-3 pt-3 pb-1">
        <Button
          type="button"
          variant={isNewActive ? "default" : "ghost"}
          onClick={handleNewProject}
          className={cn(
            "w-full justify-start gap-2.5 px-2.5 py-2 h-auto text-xs transition-all truncate cursor-pointer rounded-md border",
            isNewActive
              ? "bg-theme-gradient shadow-2xl text-white border-white/[0.08] font-semibold"
              : "text-neutral-300 hover:text-white hover:bg-[#121622] border-transparent font-medium"
          )}
        >
          <SquarePen size={15} className={cn("shrink-0 stroke-[2]", isNewActive ? "text-white" : "text-neutral-400")} />
          <span className="truncate">New</span>
        </Button>
      </div>

      {/* Recents Section */}
      <ScrollArea className="flex-1 px-3 pb-3">
        <div className="px-2.5 pt-3 pb-1.5 text-xs font-medium text-neutral-400 select-none">
          Recents
        </div>

        <div className="space-y-1">
          {recentProjects.map((project, idx) => {
            const id = project.project_id || project.id;
            const isActive = !isNewActive && activeProjectId === id;
            const title = project.title || 'Untitled Project';

            return (
              <div
                key={`${id}-${idx}`}
                className={cn(
                  "group relative flex items-center justify-between w-full rounded-md text-xs transition-all border",
                  isActive
                    ? "bg-theme-gradient shadow-2xl text-white border-white/[0.08] font-semibold"
                    : "text-neutral-400 hover:text-neutral-200 hover:bg-[#121622] border-transparent"
                )}
              >
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    if (!id) return;
                    if (onSelectProject) {
                      onSelectProject(id, project.title);
                    } else {
                      router.push(`/project/${id}`);
                    }
                  }}
                  className={cn(
                    "flex-1 min-w-0 justify-start gap-2.5 px-2.5 py-2 h-auto text-xs font-normal border-0 shadow-none hover:bg-transparent active:bg-transparent truncate text-left",
                    isActive ? "text-white font-semibold" : "text-neutral-400 hover:text-neutral-200"
                  )}
                >
                  <Diamond size={13} className={cn("shrink-0 stroke-[1.75]", isActive ? "text-white" : "text-neutral-500")} />
                  <span className="truncate">{title}</span>
                </Button>

                <ActionMenu
                  triggerClassName={cn(
                    "size-6 mr-1.5 shrink-0 rounded text-neutral-400 hover:text-white hover:bg-white/10 transition-opacity",
                    "opacity-0 group-hover:opacity-100 data-popup-open:opacity-100 data-open:opacity-100",
                    isActive && "text-white/80 hover:text-white hover:bg-white/20"
                  )}
                  label="Chat options"
                  actions={[
                    {
                      label: 'Rename',
                      icon: Pencil,
                      onClick: () => id && handleStartRename(id, title),
                    },
                    {
                      label: 'Delete',
                      icon: Trash2,
                      variant: 'destructive',
                      separated: true,
                      onClick: () => id && handleStartDelete(id, title),
                    },
                  ]}
                />
              </div>
            );
          })}
          {recentProjects.length === 0 && (
            <div className="text-[11px] text-neutral-500 text-center py-4 select-none">
              No recent chats yet.
            </div>
          )}
        </div>
      </ScrollArea>

      {/* Bottom Pro Workspace Status Card */}
      <div className="p-3 border-t border-white/[0.07] bg-[#07090F]/90">
        <Card className="p-3 rounded-2xl bg-gradient-to-b from-[#0F1420] to-[#090C13] border border-white/[0.07] shadow-[0_4px_14px_rgba(0,0,0,0.4),inset_0_1px_0_rgba(255,255,255,0.09)] ring-0 gap-2.5 py-3">
          <div className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-1.5 font-medium text-neutral-200">
              <Zap size={13} className="text-amber-400 fill-amber-400" />
              Pro Workspace
            </span>
            <span className="font-mono text-[11px] text-cyan-400 font-semibold">84%</span>
          </div>

          {/* Progress bar */}
          <Progress
            value={84}
            className="h-1.5 bg-[#05070B] border border-white/5 shadow-[inset_0_1.5px_3px_rgba(0,0,0,0.8)]"
            indicatorClassName="bg-gradient-to-r from-indigo-500 via-cyan-400 to-emerald-400 rounded-full shadow-[0_0_8px_rgba(6,182,212,0.5)]"
          />

          <div className="flex items-center justify-between text-[11px] text-neutral-500 font-mono">
            <span>2,410 / 3,000 Credits</span>
            <Button
              type="button"
              variant="link"
              size="xs"
              className="p-0 h-auto text-[11px] text-cyan-400 hover:text-cyan-300 font-mono"
            >
              Upgrade
            </Button>
          </div>
        </Card>
      </div>

      {/* Rename Chat Dialog */}
      <CommonDialog
        open={!!renamingProject}
        onOpenChange={(open) => {
          if (!open && !renameProjectMutation.isPending) {
            setRenamingProject(null);
            renameProjectMutation.reset();
          }
        }}
        title="Rename Chat"
        icon={<Pencil size={18} className="text-cyan-400" />}
        description="Enter a new title for this chat."
        maxWidth="sm"
        footer={
          <>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setRenamingProject(null);
                renameProjectMutation.reset();
              }}
              disabled={renameProjectMutation.isPending}
              className="text-xs"
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="default"
              size="sm"
              onClick={handleConfirmRename}
              disabled={!renameTitle.trim() || renameProjectMutation.isPending}
              className="text-xs font-semibold px-4"
            >
              {renameProjectMutation.isPending ? 'Saving...' : 'Save'}
            </Button>
          </>
        }
      >
        <div className="py-2 space-y-2">
          <Input
            autoFocus
            value={renameTitle}
            onChange={(e) => setRenameTitle(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                handleConfirmRename();
              }
            }}
            placeholder="Chat title..."
            disabled={renameProjectMutation.isPending}
            className="bg-[#141824] border-white/[0.1] text-xs text-white placeholder-neutral-500 focus:border-cyan-500 h-9 rounded-xl"
          />
          {renameProjectMutation.error && (
            <div className="text-xs text-red-400">
              {renameProjectMutation.error instanceof Error
                ? renameProjectMutation.error.message
                : 'Failed to rename chat.'}
            </div>
          )}
        </div>
      </CommonDialog>

      {/* Delete Chat Confirmation Dialog */}
      <CommonDialog
        open={!!deletingProject}
        onOpenChange={(open) => {
          if (!open && !deleteProjectMutation.isPending) {
            setDeletingProject(null);
            deleteProjectMutation.reset();
          }
        }}
        title="Delete Chat"
        icon={<Trash2 size={18} className="text-red-400" />}
        description={`Are you sure you want to delete "${deletingProject?.title}"? This cannot be undone and will delete all generated files and history.`}
        maxWidth="sm"
        footer={
          <>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setDeletingProject(null);
                deleteProjectMutation.reset();
              }}
              disabled={deleteProjectMutation.isPending}
              className="text-xs"
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              onClick={handleConfirmDelete}
              disabled={deleteProjectMutation.isPending}
              className="text-xs font-semibold px-4"
            >
              {deleteProjectMutation.isPending ? 'Deleting...' : 'Delete'}
            </Button>
          </>
        }
      >
        <div className="py-1 space-y-2">
          <div className="text-xs text-neutral-400">
            This will permanently remove the chat and its associated preview.
          </div>
          {deleteProjectMutation.error && (
            <div className="text-xs text-red-400">
              {deleteProjectMutation.error instanceof Error
                ? deleteProjectMutation.error.message
                : 'Failed to delete chat.'}
            </div>
          )}
        </div>
      </CommonDialog>
    </aside>
  );
}
