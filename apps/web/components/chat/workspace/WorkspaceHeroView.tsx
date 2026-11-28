// components/chat/workspace/WorkspaceHeroView.tsx
'use client';

import { Menu } from 'lucide-react';
import ProjectSidebar from '@/components/projects/ProjectSidebar';
import { CommonResizable } from '@/components/ui/common-resizable';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { InteractiveCursorBackground } from '@/components/ui/interactive-cursor-background';
import { NewProjectHero } from '@/components/chat/NewProjectHero';

interface WorkspaceHeroViewProps {
  projectId: string;
  sidebarRef: React.RefObject<any>;
  isSidebarCollapsed: boolean;
  onSidebarCollapseChange: (collapsed: boolean) => void;
  onSelectProject: (id: string, title?: string) => void;
  mode: 'plan' | 'build';
  onModeChange: (mode: 'plan' | 'build') => void;
  isGenerating: boolean;
  onSend: (prompt: string, files?: any[], mode?: 'plan' | 'build') => void;
  onStop: () => void;
  onFilesUploaded: (file: any) => void;
  chatAttachedFiles: string[];
  onChatAttachedFilesChange: React.Dispatch<React.SetStateAction<string[]>>;
}

export function WorkspaceHeroView({
  projectId,
  sidebarRef,
  isSidebarCollapsed,
  onSidebarCollapseChange,
  onSelectProject,
  mode,
  onModeChange,
  isGenerating,
  onSend,
  onStop,
  onFilesUploaded,
  chatAttachedFiles,
  onChatAttachedFilesChange,
}: WorkspaceHeroViewProps) {
  return (
    <div className="flex h-screen w-full bg-[#080A10] text-[#F8FAFC] overflow-hidden relative">
      <CommonResizable
        direction="horizontal"
        autoSaveId="forge-workspace-new-v2"
        panels={[
          {
            id: 'sidebar',
            defaultSize: '18%',
            minSize: '10%',
            maxSize: '35%',
            collapsible: true,
            collapsedSize: 0,
            panelRef: sidebarRef,
            onResize: (size) => onSidebarCollapseChange(size.asPercentage === 0),
            children: (
              <ProjectSidebar
                className="border-r-0"
                activeProjectId={projectId}
                onSelectProject={onSelectProject}
                onCollapse={() => sidebarRef.current?.collapse()}
              />
            ),
          },
          {
            id: 'hero',
            defaultSize: '82%',
            children: (
              <div className="relative flex-1 h-full w-full flex flex-col items-center justify-center overflow-y-auto bg-[#080B10]">
                {/* Floating Expand Sidebar Button when collapsed */}
                {isSidebarCollapsed && (
                  <div className="absolute top-4 left-4 z-20">
                    <Tooltip title="Expand sidebar" side="right">
                      <Button
                        type="button"
                        variant="ghost"
                        onClick={() => sidebarRef.current?.expand()}
                        className="size-8 p-0 text-neutral-400 hover:text-white bg-[#141824]/90 backdrop-blur-md hover:bg-[#1A2030] border border-white/[0.09] rounded-lg shadow-lg cursor-pointer"
                      >
                        <Menu size={16} />
                      </Button>
                    </Tooltip>
                  </div>
                )}

                {/* Interactive Cursor Background */}
                <InteractiveCursorBackground />

                {/* Lovable-Style Hero Centerpiece */}
                <NewProjectHero
                  projectId={projectId}
                  onSend={onSend}
                  onStop={onStop}
                  isGenerating={isGenerating}
                  mode={mode}
                  onModeChange={onModeChange}
                  disabled={isGenerating}
                  onFilesUploaded={onFilesUploaded}
                  attachedFiles={chatAttachedFiles}
                  onAttachedFilesChange={onChatAttachedFilesChange}
                />
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}
