// components/chat/workspace/WorkspaceChatPanel.tsx
'use client';

import { Menu, PanelLeftClose, PanelRightOpen } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import AgentTimeline from '@/components/chat/AgentTimeline';
import ChatInput from '@/components/chat/ChatInput';
import { useGenerationStore } from '@/store/generationStore';
import { getActiveClarificationCategory } from '@/lib/projectUtils';
import { cn } from 'cn';

interface WorkspaceChatPanelProps {
  projectId: string;
  displayTitle: string;
  isSidebarCollapsed: boolean;
  hasPreview: boolean;
  isPreviewCollapsed: boolean;
  sidebarRef: React.RefObject<any>;
  chatRef: React.RefObject<any>;
  previewRef: React.RefObject<any>;
  chatTurns: any[];
  events: any[];
  projectFiles: any[];
  isGenerating: boolean;
  isLoadingHistory: boolean;
  error?: string | null;
  mode: 'plan' | 'build';
  onModeChange: (mode: 'plan' | 'build') => void;
  activeTurnId?: string | null;
  onSelectTurn: (turnId: string | null) => void;
  onRestoreVersion?: (turnId?: string) => void;
  onEditTurn?: (turnId: string, editedPrompt: string, attachedFiles?: string[]) => Promise<void> | void;
  isRestoring?: boolean;
  onSelectSuggestion: (text: string) => void;
  onRetryTurn: (turnId: string, prompt: string, attachedFiles?: string[]) => void;
  onResumeGeneration: (...args: any[]) => void;
  onStopGeneration: () => void;
  onStreamGeneration: (prompt: string, files?: any[], mode?: 'plan' | 'build') => void;
  onAddProjectFile: (file: any) => void;
  chatAttachedFiles: string[];
  onChatAttachedFilesChange: React.Dispatch<React.SetStateAction<string[]>>;
}

export function WorkspaceChatPanel({
  projectId,
  displayTitle,
  isSidebarCollapsed,
  hasPreview,
  isPreviewCollapsed,
  sidebarRef,
  chatRef,
  previewRef,
  chatTurns,
  events,
  projectFiles,
  isGenerating,
  isLoadingHistory,
  error,
  mode,
  onModeChange,
  activeTurnId,
  onSelectTurn,
  onRestoreVersion,
  onEditTurn,
  isRestoring,
  onSelectSuggestion,
  onRetryTurn,
  onResumeGeneration,
  onStopGeneration,
  onStreamGeneration,
  onAddProjectFile,
  chatAttachedFiles,
  onChatAttachedFilesChange,
}: WorkspaceChatPanelProps) {
  const handleChatSend = (prompt: string, files?: any[], sendMode?: 'plan' | 'build') => {
    const currentRun = useGenerationStore.getState().runs[projectId];
    const { isAwaiting, category } = getActiveClarificationCategory(currentRun, chatTurns);
    if (isAwaiting) {
      onResumeGeneration(prompt, 'answer', category);
    } else {
      onStreamGeneration(prompt, files, sendMode || mode);
    }
  };

  return (
    <div
      className={cn(
        'flex flex-col h-full w-full overflow-hidden bg-[#0E121A]',
        hasPreview && 'border-r border-white/[0.07]'
      )}
    >
      {/* Chat Header */}
      <div className="h-12 border-b border-white/[0.07] bg-gradient-to-b from-[#111520] to-[#0D1018] flex items-center px-3.5 text-sm font-medium text-neutral-200 justify-between shrink-0 gap-2 shadow-[0_4px_16px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.08)]">
        <div className="flex items-center gap-2 min-w-0">
          {/* Kebab/menu appears on left corner of chat ONLY once sidebar is collapsed */}
          {isSidebarCollapsed && (
            <Tooltip title="Expand sidebar" side="bottom">
              <Button
                type="button"
                variant="ghost"
                onClick={() => sidebarRef.current?.expand()}
                className="size-7.5 p-0 text-neutral-400 hover:text-white bg-[#141824] hover:bg-[#1A2030] border border-white/[0.06] hover:border-white/[0.12] rounded-lg shadow-[0_2px_4px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.08)] active:translate-y-px shrink-0 transition-all cursor-pointer"
              >
                <Menu size={16} />
              </Button>
            </Tooltip>
          )}
          <span className="truncate font-heading font-bold tracking-tight text-white flex items-center gap-2 text-xs sm:text-sm min-w-0">
            <span className="truncate">{displayTitle}</span>
          </span>
        </div>

        {/* Right corner of chat header */}
        <div className="flex items-center gap-1.5 shrink-0">
          {/* Expand preview button (shown only if preview exists AND is collapsed) */}
          {hasPreview && isPreviewCollapsed && (
            <Tooltip title="Expand preview" side="bottom">
              <Button
                type="button"
                variant="ghost"
                onClick={() => previewRef.current?.expand()}
                className="size-7.5 p-0 text-cyan-400 bg-[#141824] hover:bg-[#1A2030] border border-cyan-500/30 hover:border-cyan-500/50 rounded-lg shadow-[0_2px_6px_rgba(6,182,212,0.25),inset_0_1px_0_rgba(255,255,255,0.1)] active:translate-y-px transition-all cursor-pointer"
              >
                <PanelRightOpen size={16} />
              </Button>
            </Tooltip>
          )}

          {/* Collapse chat icon (only shown if preview exists) */}
          {hasPreview && (
            <Tooltip title="Collapse chat" side="bottom">
              <Button
                type="button"
                variant="ghost"
                onClick={() => chatRef.current?.collapse()}
                className="size-7.5 p-0 text-neutral-400 hover:text-white bg-[#141824] hover:bg-[#1A2030] border border-white/[0.06] hover:border-white/[0.12] rounded-lg shadow-[0_2px_4px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.08)] active:translate-y-px transition-all cursor-pointer"
              >
                <PanelLeftClose size={16} />
              </Button>
            </Tooltip>
          )}
        </div>
      </div>

      {/* Scrollable AgentTimeline Component */}
      <div className="flex-1 min-h-0 overflow-hidden flex flex-col">
        <AgentTimeline
          projectId={projectId}
          chatTurns={chatTurns}
          events={events}
          projectFiles={projectFiles}
          isGenerating={isGenerating}
          isLoading={isLoadingHistory}
          error={error}
          onSelectSuggestion={onSelectSuggestion}
          onRetryTurn={onRetryTurn}
          onAnswerClarification={onResumeGeneration}
          onStop={onStopGeneration}
          activeTurnId={activeTurnId}
          onSelectTurn={onSelectTurn}
          onRestoreVersion={onRestoreVersion}
          onEditTurn={onEditTurn}
          isRestoring={isRestoring}
        />
      </div>

      {/* Fixed Chat Input with RAG Document Attachment at the bottom */}
      <ChatInput
        projectId={projectId}
        onSend={handleChatSend}
        onStop={onStopGeneration}
        isGenerating={isGenerating}
        mode={mode}
        onModeChange={onModeChange}
        disabled={isGenerating}
        onFilesUploaded={onAddProjectFile}
        attachedFiles={chatAttachedFiles}
        onAttachedFilesChange={onChatAttachedFilesChange}
      />
    </div>
  );
}
