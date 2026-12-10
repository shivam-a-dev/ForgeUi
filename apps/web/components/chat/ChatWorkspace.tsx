// components/chat/ChatWorkspace.tsx
'use client';

import { useState, useEffect } from 'react';
import { useStreamGeneration } from '@/hooks/useStreamGeneration';
import { useProjectCollaboration } from '@/hooks/useProjectCollaboration';
import { useGenerationStore } from '@/store/generationStore';
import { useWorkspaceProject } from '@/hooks/useWorkspaceProject';
import { usePreviewActions } from '@/hooks/usePreviewActions';
import ProjectSidebar from '@/components/projects/ProjectSidebar';
import { CommonResizable, usePanelRef } from '@/components/ui/common-resizable';
import { PreviewTab } from '@/components/preview/PreviewToolbar';

import { WorkspaceLoadingView } from '@/components/chat/workspace/WorkspaceLoadingView';
import { WorkspaceHeroView } from '@/components/chat/workspace/WorkspaceHeroView';
import { WorkspaceChatPanel } from '@/components/chat/workspace/WorkspaceChatPanel';
import { WorkspacePreviewPanel } from '@/components/chat/workspace/WorkspacePreviewPanel';

export interface ChatWorkspaceProps {
  projectId: string;
  projectTitle: string;
  initialMessages?: any[];
}

export default function ChatWorkspace({
  projectId: initialProjectId,
  projectTitle: initialProjectTitle,
}: ChatWorkspaceProps) {
  // 1. Project Routing & Live Title Hook
  const { projectId, displayTitle, handleSelectProject } = useWorkspaceProject({
    initialProjectId,
    initialProjectTitle,
  });

  // 2. Stream Generation Hook
  const {
    chatTurns,
    events,
    projectFiles,
    addProjectFile,
    isGenerating,
    isRestoring,
    isLoadingHistory,
    error,
    streamGeneration,
    retryGeneration,
    stopGeneration,
    resumeGeneration,
    restoreVersion,
    editAndResendTurn,
    screenshotUrl,
    reactCode,
    generatedFiles,
    generatedDependencies,
    activeTurnId,
    setActiveTurnId,
    routes,
    versions,
    activeVersionNumber,
    activeVersionTurnId,
  } = useStreamGeneration(projectId);

  // 3. Real-Time Collaborator Presence (Supabase Realtime) & Live Sync
  const {
    members: projectMembers,
    activeEditorName,
  } = useProjectCollaboration(projectId, { isGenerating });

  // 4. Browser Agent Live Streaming
  const currentRun = useGenerationStore((state) => state.runs[projectId]);
  const browserStreamFrame = currentRun?.browserStreamFrame || null;
  const browserStreamAction = currentRun?.browserStreamAction || null;
  const isLiveAgentStreaming = Boolean(browserStreamFrame && isGenerating);

  // 4. Workspace Viewport & Layout States
  const [mode, setMode] = useState<'plan' | 'build'>('plan');
  const [previewTab, setPreviewTab] = useState<PreviewTab>('preview');
  const [viewMode, setViewMode] = useState<'desktop' | 'mobile'>('desktop');
  const [currentRoute, setCurrentRoute] = useState<string>('/');
  const [chatAttachedFiles, setChatAttachedFiles] = useState<string[]>([]);

  const sidebarRef = usePanelRef();
  const chatRef = usePanelRef();
  const previewRef = usePanelRef();

  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isChatCollapsed, setIsChatCollapsed] = useState(false);
  const [isPreviewCollapsed, setIsPreviewCollapsed] = useState(false);

  // Reset per-project UI state when switching projects
  useEffect(() => {
    setCurrentRoute('/');
    setPreviewTab('preview');
    setChatAttachedFiles([]);
  }, [projectId]);

  // Keep currentRoute synchronized with available dynamic routes
  useEffect(() => {
    if (routes && routes.length > 0) {
      if (!routes.some((r) => r.path === currentRoute)) {
        setCurrentRoute(routes[0].path);
      }
    }
  }, [routes, currentRoute]);

  const MAX_CHAT_FILES = 10;
  const handleAddFilesToChat = (filenames: string[]) => {
    setChatAttachedFiles((prev) => {
      const combined = Array.from(new Set([...prev, ...filenames]));
      return combined.slice(0, MAX_CHAT_FILES);
    });
    setPreviewTab('preview');
  };

  // 5. Preview Action Handlers (Open in new tab, iframe refresh)
  const { handleOpenNewTab, handleRefreshPreview } = usePreviewActions({
    generatedFiles,
    reactCode,
    generatedDependencies,
    currentRoute,
    viewMode,
  });

  // Preview is only visible when actual code generation artifacts exist for this project
  const hasPreview = Boolean(
    reactCode ||
    (generatedFiles && Object.keys(generatedFiles).length > 0)
  );

  // New project hero is shown ONLY when not loading and confirmed empty
  const isNewProject =
    !isLoadingHistory && !isGenerating && (!chatTurns || chatTurns.length === 0) && !reactCode;

  // 1. Loading State: Smooth Studio Loader while history is fetching from server
  if (isLoadingHistory) {
    return (
      <WorkspaceLoadingView
        projectId={projectId}
        sidebarRef={sidebarRef}
        onSelectProject={handleSelectProject}
        onSidebarCollapseChange={setIsSidebarCollapsed}
      />
    );
  }

  // 2. New Project Centerpiece Hero (only when confirmed untouched new project)
  if (isNewProject) {
    return (
      <WorkspaceHeroView
        projectId={projectId}
        sidebarRef={sidebarRef}
        isSidebarCollapsed={isSidebarCollapsed}
        onSidebarCollapseChange={setIsSidebarCollapsed}
        onSelectProject={handleSelectProject}
        mode={mode}
        onModeChange={setMode}
        isGenerating={isGenerating}
        onSend={(prompt, files, sendMode) => streamGeneration(prompt, files, sendMode || mode)}
        onStop={stopGeneration}
        onFilesUploaded={addProjectFile}
        chatAttachedFiles={chatAttachedFiles}
        onChatAttachedFilesChange={setChatAttachedFiles}
      />
    );
  }

  // 3. Active Workspace Layout (Preview panel is hidden if there is no code generation or preview)
  return (
    <div className="flex h-screen w-full bg-[#090B10] text-[#F8FAFC] overflow-hidden relative">
      <CommonResizable
        direction="horizontal"
        autoSaveId={hasPreview ? 'forge-workspace-3panel-v5' : 'forge-workspace-2panel-v1'}
        panels={[
          {
            id: 'sidebar',
            defaultSize: '18%',
            minSize: '10%',
            maxSize: '35%',
            collapsible: true,
            collapsedSize: 0,
            panelRef: sidebarRef,
            onResize: (size) => setIsSidebarCollapsed(size.asPercentage === 0),
            children: (
              <ProjectSidebar
                className="border-r-0"
                activeProjectId={projectId}
                onSelectProject={handleSelectProject}
                onCollapse={() => sidebarRef.current?.collapse()}
              />
            ),
          },
          {
            id: 'chat',
            defaultSize: hasPreview ? '37%' : '82%',
            minSize: hasPreview ? '18%' : '40%',
            maxSize: hasPreview ? '70%' : '100%',
            collapsible: hasPreview,
            collapsedSize: 0,
            panelRef: chatRef,
            onResize: (size) => setIsChatCollapsed(size.asPercentage === 0),
            children: (
              <WorkspaceChatPanel
                projectId={projectId}
                displayTitle={displayTitle}
                isSidebarCollapsed={isSidebarCollapsed}
                hasPreview={hasPreview}
                isPreviewCollapsed={isPreviewCollapsed}
                sidebarRef={sidebarRef}
                chatRef={chatRef}
                previewRef={previewRef}
                chatTurns={chatTurns}
                events={events}
                projectFiles={projectFiles}
                isGenerating={isGenerating}
                isLoadingHistory={isLoadingHistory}
                error={error}
                mode={mode}
                onModeChange={setMode}
                activeTurnId={activeTurnId}
                onSelectTurn={setActiveTurnId}
                onRestoreVersion={restoreVersion}
                onEditTurn={async (turnId, editedPrompt, attachedFiles) => {
                  if (!isGenerating) {
                    await editAndResendTurn(turnId, editedPrompt, attachedFiles, mode);
                  }
                }}
                isRestoring={isRestoring}
                onSelectSuggestion={(text) => !isGenerating && streamGeneration(text, [], mode)}
                onRetryTurn={(turnId, prompt, attachedFiles) => !isGenerating && retryGeneration(turnId, prompt, mode, attachedFiles)}
                onResumeGeneration={resumeGeneration}
                onStopGeneration={stopGeneration}
                onStreamGeneration={streamGeneration}
                onAddProjectFile={addProjectFile}
                chatAttachedFiles={chatAttachedFiles}
                onChatAttachedFilesChange={setChatAttachedFiles}
              />
            ),
          },
          ...(hasPreview
            ? [
                {
                  id: 'preview',
                  defaultSize: '45%',
                  minSize: '20%',
                  collapsible: true,
                  collapsedSize: 0,
                  panelRef: previewRef,
                  onResize: (size: any) => setIsPreviewCollapsed(size.asPercentage === 0),
                  children: (
                    <WorkspacePreviewPanel
                      projectId={projectId}
                      displayTitle={displayTitle}
                      previewTab={previewTab}
                      onTabChange={setPreviewTab}
                      viewMode={viewMode}
                      onViewModeChange={setViewMode}
                      currentRoute={currentRoute}
                      routes={routes}
                      onRouteChange={setCurrentRoute}
                      versions={versions}
                      activeTurnId={activeTurnId}
                      activeVersionNumber={activeVersionNumber}
                      activeVersionTurnId={activeVersionTurnId}
                      onSelectVersion={setActiveTurnId}
                      onRestoreVersion={restoreVersion}
                      isRestoring={isRestoring}
                      isLiveAgentStreaming={isLiveAgentStreaming}
                      isChatCollapsed={isChatCollapsed}
                      isSidebarCollapsed={isSidebarCollapsed}
                      sidebarRef={sidebarRef}
                      chatRef={chatRef}
                      previewRef={previewRef}
                      onOpenNewTab={handleOpenNewTab}
                      onRefresh={handleRefreshPreview}
                      reactCode={reactCode}
                      generatedFiles={generatedFiles}
                      generatedDependencies={generatedDependencies}
                      browserStreamFrame={browserStreamFrame}
                      browserStreamAction={browserStreamAction}
                      isGenerating={isGenerating}
                      onAddFilesToChat={handleAddFilesToChat}
                      collaborators={projectMembers}
                      activeEditorName={activeEditorName}
                    />
                  ),
                },
              ]
            : []),
        ]}
      />
    </div>
  );
}