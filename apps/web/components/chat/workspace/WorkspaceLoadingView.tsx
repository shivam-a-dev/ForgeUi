// components/chat/workspace/WorkspaceLoadingView.tsx
'use client';

import ProjectSidebar from '@/components/projects/ProjectSidebar';
import { CommonResizable } from '@/components/ui/common-resizable';
import { ForgeLoader } from '@/components/ui/forge-loader';

interface WorkspaceLoadingViewProps {
  projectId: string;
  sidebarRef: React.RefObject<any>;
  onSelectProject: (id: string, title?: string) => void;
  onSidebarCollapseChange: (collapsed: boolean) => void;
}

export function WorkspaceLoadingView({
  projectId,
  sidebarRef,
  onSelectProject,
  onSidebarCollapseChange,
}: WorkspaceLoadingViewProps) {
  return (
    <div className="flex h-screen w-full bg-[#080A10] text-[#F8FAFC] overflow-hidden relative">
      <CommonResizable
        direction="horizontal"
        autoSaveId="forge-workspace-loading"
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
            id: 'loading-content',
            defaultSize: '82%',
            children: (
              <div className="flex-1 h-full w-full flex items-center justify-center bg-[#090B10] bg-drafting-grid">
                <ForgeLoader
                  label="Loading Studio Canvas..."
                  sublabel="Connecting to Tactile Midnight Studio..."
                  size="lg"
                  showSteps={false}
                />
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}
