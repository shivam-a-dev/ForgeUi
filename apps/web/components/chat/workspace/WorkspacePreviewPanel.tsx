// components/chat/workspace/WorkspacePreviewPanel.tsx
'use client';

import dynamic from 'next/dynamic';
import { Menu, PanelLeftOpen, PanelRightClose, Play } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { CommonLoader } from '@/components/ui/common-loader';
import PreviewToolbar, { PreviewTab } from '@/components/preview/PreviewToolbar';
import { LiveAgentViewer } from '@/components/preview/LiveAgentViewer';

// Dynamic imports — browser-only components
const SandpackPreview = dynamic(
  () => import('@/components/preview/SandpackPreview'),
  {
    ssr: false,
    loading: () => (
      <CommonLoader
        label="Forging live preview..."
        sublabel="Compiling reactive AST nodes..."
        showSteps={true}
        className="bg-[#090B10]/95 bg-drafting-grid"
      />
    ),
  }
);

const CodeTab = dynamic(
  () => import('@/components/preview/CodeTab'),
  {
    ssr: false,
    loading: () => (
      <CommonLoader
        label="Synthesizing code..."
        sublabel="Building component tree..."
        showSteps={true}
        className="bg-[#090B10]/95 bg-drafting-grid"
      />
    ),
  }
);

const FilesTab = dynamic(
  () => import('@/components/preview/FilesTab'),
  {
    ssr: false,
    loading: () => (
      <CommonLoader
        label="Resolving project files..."
        sublabel="Indexing collections & assets..."
        showSteps={true}
        className="bg-[#090B10]/95 bg-drafting-grid"
      />
    ),
  }
);

interface WorkspacePreviewPanelProps {
  projectId: string;
  displayTitle: string;
  previewTab: PreviewTab;
  onTabChange: (tab: PreviewTab) => void;
  viewMode: 'desktop' | 'mobile';
  onViewModeChange: (mode: 'desktop' | 'mobile') => void;
  currentRoute: string;
  routes: any[];
  onRouteChange: (route: string) => void;
  versions?: any[];
  activeTurnId?: string | null;
  onSelectVersion: (turnId: string | null) => void;
  isLiveAgentStreaming: boolean;
  isChatCollapsed: boolean;
  isSidebarCollapsed: boolean;
  sidebarRef: React.RefObject<any>;
  chatRef: React.RefObject<any>;
  previewRef: React.RefObject<any>;
  onOpenNewTab: () => void;
  onRefresh: () => void;
  reactCode?: string | null;
  generatedFiles?: Record<string, string> | null;
  generatedDependencies?: Record<string, string> | null;
  browserStreamFrame?: string | null;
  browserStreamAction?: any;
  isGenerating: boolean;
  onAddFilesToChat: (filenames: string[]) => void;
}

export function WorkspacePreviewPanel({
  projectId,
  displayTitle,
  previewTab,
  onTabChange,
  viewMode,
  onViewModeChange,
  currentRoute,
  routes,
  onRouteChange,
  versions,
  activeTurnId,
  onSelectVersion,
  isLiveAgentStreaming,
  isChatCollapsed,
  isSidebarCollapsed,
  sidebarRef,
  chatRef,
  previewRef,
  onOpenNewTab,
  onRefresh,
  reactCode,
  generatedFiles,
  generatedDependencies,
  browserStreamFrame,
  browserStreamAction,
  isGenerating,
  onAddFilesToChat,
}: WorkspacePreviewPanelProps) {
  return (
    <div className="flex flex-col h-full w-full overflow-hidden bg-[#090B10] bg-drafting-grid relative">
      {/* Preview Header & Toolbar */}
      <PreviewToolbar
        activeTab={previewTab}
        onTabChange={onTabChange}
        viewMode={viewMode}
        onViewModeChange={onViewModeChange}
        currentRoute={currentRoute}
        routes={routes}
        onRouteChange={onRouteChange}
        onOpenNewTab={onOpenNewTab}
        onRefresh={onRefresh}
        versions={versions}
        activeTurnId={activeTurnId}
        onSelectVersion={onSelectVersion}
        isLiveAgentStreaming={isLiveAgentStreaming}
        leftActions={
          isChatCollapsed && (
            <>
              {isSidebarCollapsed && (
                <Tooltip title="Expand sidebar" side="bottom">
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => sidebarRef.current?.expand()}
                    className="h-7.5 w-7.5 p-0 text-neutral-400 hover:text-white hover:bg-white/[0.06] rounded-lg shrink-0 transition-colors cursor-pointer"
                  >
                    <Menu size={16} />
                  </Button>
                </Tooltip>
              )}
              <Tooltip title="Expand chat" side="bottom">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => chatRef.current?.expand()}
                  className="h-7.5 w-7.5 p-0 text-neutral-400 hover:text-white hover:bg-white/[0.06] rounded-lg shrink-0 transition-colors cursor-pointer"
                >
                  <PanelLeftOpen size={16} />
                </Button>
              </Tooltip>
            </>
          )
        }
        rightActions={
          <Tooltip title="Collapse preview" side="bottom">
            <Button
              type="button"
              variant="ghost"
              onClick={() => previewRef.current?.collapse()}
              className="h-7.5 w-7.5 p-0 text-neutral-400 hover:text-white hover:bg-white/[0.06] rounded-lg transition-colors cursor-pointer"
            >
              <PanelRightClose size={16} />
            </Button>
          </Tooltip>
        }
      />

      {/* Preview, Live Agent, Files, or Code Content */}
      <div className="flex-1 min-h-0 w-full h-full overflow-hidden">
        {previewTab === 'preview' ? (
          generatedFiles || reactCode ? (
            <SandpackPreview
              key={`${projectId}:${activeTurnId || 'latest'}`}
              projectId={projectId}
              reactCode={reactCode || ''}
              generatedFiles={generatedFiles}
              generatedDependencies={generatedDependencies}
              currentRoute={currentRoute}
              viewMode={viewMode}
            />
          ) : (
            <div className="flex-1 h-full flex items-center justify-center bg-slate-900">
              <div className="text-center space-y-3">
                <div className="w-16 h-16 mx-auto rounded-2xl bg-slate-800/50 border border-slate-700/50 flex items-center justify-center">
                  <Play size={24} className="text-slate-600" />
                </div>
                <p className="text-slate-500 text-sm">Interactive preview will appear here</p>
              </div>
            </div>
          )
        ) : previewTab === 'agent' ? (
          <div className="h-full w-full p-4 flex flex-col items-center justify-center bg-[#07090F]">
            <LiveAgentViewer
              frame={browserStreamFrame ?? null}
              action={browserStreamAction}
              isGenerating={isGenerating}
              className="w-full h-full max-w-5xl"
            />
          </div>
        ) : previewTab === 'files' ? (
          <FilesTab
            projectId={projectId}
            onClose={() => onTabChange('preview')}
            onAddToChat={onAddFilesToChat}
          />
        ) : (
          <CodeTab
            reactCode={reactCode || ''}
            generatedFiles={generatedFiles}
            generatedDependencies={generatedDependencies}
            projectTitle={displayTitle}
            onClose={() => onTabChange('preview')}
          />
        )}
      </div>
    </div>
  );
}
