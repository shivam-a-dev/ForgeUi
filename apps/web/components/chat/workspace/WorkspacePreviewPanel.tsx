// components/chat/workspace/WorkspacePreviewPanel.tsx
'use client';

import dynamic from 'next/dynamic';
import { History, Loader2, Menu, PanelLeftOpen, PanelRightClose, Play, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { CommonLoader } from '@/components/ui/common-loader';
import PreviewToolbar, { PreviewTab } from '@/components/preview/PreviewToolbar';
import { LiveAgentViewer } from '@/components/preview/LiveAgentViewer';
import { ProjectMemberView } from '@/hooks/useProjectCollaboration';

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
  activeVersionNumber?: number | null;
  activeVersionTurnId?: string | null;
  onSelectVersion: (turnId: string | null) => void;
  onRestoreVersion?: (turnId?: string) => void;
  isRestoring?: boolean;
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
  collaborators?: ProjectMemberView[];
  activeEditorName?: string | null;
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
  activeVersionNumber,
  activeVersionTurnId,
  onSelectVersion,
  onRestoreVersion,
  isRestoring = false,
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
  collaborators,
  activeEditorName,
}: WorkspacePreviewPanelProps) {
  const activeVersion =
    activeTurnId && versions && versions.length > 0
      ? versions.find((v) => v.turn_id === activeTurnId) || null
      : null;
  const currentHeadTurnId =
    activeVersionTurnId ||
    (versions && versions.length > 0 ? versions[versions.length - 1].turn_id : null);
  const currentHeadVersion =
    activeVersionNumber ||
    (versions && versions.length > 0 ? versions[versions.length - 1].version : null);
  const isViewingOlderVersion = Boolean(
    activeVersion && currentHeadTurnId && activeVersion.turn_id !== currentHeadTurnId
  );

  return (
    <div className="flex flex-col h-full w-full overflow-hidden bg-[#090B10] bg-drafting-grid relative">
      {/* Preview Header & Toolbar */}
      <PreviewToolbar
        projectId={projectId}
        projectTitle={displayTitle}
        collaborators={collaborators}
        activeEditorName={activeEditorName}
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
        activeVersionNumber={currentHeadVersion}
        activeVersionTurnId={currentHeadTurnId}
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

      {/* Lovable-style Historical Version Preview Banner */}
      {isViewingOlderVersion && activeVersion && (
        <div className="px-3.5 py-2 bg-amber-500/10 border-b border-amber-500/25 flex items-center justify-between gap-3 shrink-0 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <History size={13} className="text-amber-400 shrink-0" />
            <span className="text-amber-200 font-medium shrink-0">
              Viewing v{activeVersion.version}
            </span>
            <span className="text-amber-300/75 truncate hidden sm:inline">
              (read-only preview — restore to continue building from this version)
            </span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Button
              type="button"
              variant="ghost"
              size="xs"
              disabled={isRestoring}
              onClick={() => onSelectVersion(null)}
              className="h-7 px-2.5 text-[11px] text-neutral-300 hover:text-white hover:bg-white/[0.08] rounded-lg cursor-pointer"
            >
              Back to latest
            </Button>
            {onRestoreVersion && (
              <Button
                type="button"
                size="xs"
                disabled={isGenerating || isRestoring}
                onClick={() => onRestoreVersion(activeVersion.turn_id)}
                className="h-7 px-3 text-[11px] font-medium bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 border border-amber-400/40 rounded-lg cursor-pointer flex items-center gap-1.5 transition-all"
              >
                {isRestoring ? (
                  <>
                    <Loader2 size={11} className="animate-spin" />
                    <span>Restoring...</span>
                  </>
                ) : (
                  <>
                    <RotateCcw size={11} />
                    <span>Restore v{activeVersion.version}</span>
                  </>
                )}
              </Button>
            )}
          </div>
        </div>
      )}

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
