// components/preview/PreviewToolbar.tsx
'use client';

import * as React from 'react';
import {
  Box,
  Code2,
  ExternalLink,
  Eye,
  FileText,
  Globe,
  Monitor,
  Share2,
  Smartphone,
  X,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { CommonTabs, TabOption } from '@/components/ui/common-tabs';
import { Tooltip } from '@/components/ui/tooltip';
import { CollaboratorAvatars } from '@/components/preview/CollaboratorAvatars';
import { PreviewRouteSelect, RouteOption } from '@/components/preview/PreviewRouteSelect';
import { PreviewVersionMenu } from '@/components/preview/PreviewVersionMenu';
import { ShareExportPopup } from '@/components/preview/ShareExportModal';
import { ProjectMemberView } from '@/hooks/useProjectCollaboration';
import { ProjectVersion } from '@/lib/types';
import { cn } from 'cn';

export type PreviewTab = 'preview' | 'files' | 'code' | 'agent' | 'more';
export type DeviceViewMode = 'desktop' | 'mobile';
export type { RouteOption };

const DEFAULT_ROUTES: RouteOption[] = [{ path: '/', label: 'Overview', hasInspect: true }];

const TAB_TITLES: Partial<Record<PreviewTab, string>> = {
  code: 'Code',
  files: 'Files',
  agent: 'Live Agent Browser',
};

function ToolbarIconButton({
  title,
  icon,
  onClick,
  className,
}: {
  title: string;
  icon: React.ReactNode;
  onClick?: () => void;
  className?: string;
}) {
  return (
    <Tooltip title={title} side="bottom">
      <Button
        type="button"
        variant="ghost"
        size="xs"
        onClick={onClick}
        className={cn(
          'size-7.5 p-0 rounded-lg text-neutral-400 hover:text-white bg-[#0F131D] hover:bg-[#161C2A] border border-white/[0.06] hover:border-white/[0.12] shadow-[0_2px_4px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.08)] active:translate-y-px active:shadow-none transition-all shrink-0 cursor-pointer',
          className
        )}
      >
        {icon}
      </Button>
    </Tooltip>
  );
}

export interface PreviewToolbarProps {
  leftActions?: React.ReactNode;
  rightActions?: React.ReactNode;
  activeTab?: PreviewTab;
  onTabChange?: (tab: PreviewTab) => void;
  viewMode?: DeviceViewMode;
  onViewModeChange?: (mode: DeviceViewMode) => void;
  currentRoute?: string;
  routes?: RouteOption[];
  onRouteChange?: (route: string) => void;
  onRefresh?: () => void;
  onOpenNewTab?: () => void;
  projectId?: string;
  projectTitle?: string;
  collaborators?: ProjectMemberView[];
  activeEditorName?: string | null;
  onShare?: () => void;
  onPublish?: () => void;
  versions?: ProjectVersion[];
  activeTurnId?: string | null;
  activeVersionNumber?: number | null;
  activeVersionTurnId?: string | null;
  onSelectVersion?: (turnId: string | null) => void;
  isLiveAgentStreaming?: boolean;
  className?: string;
}

export function PreviewToolbar({
  leftActions,
  rightActions,
  activeTab: controlledTab,
  onTabChange,
  viewMode: controlledViewMode,
  onViewModeChange,
  currentRoute: controlledRoute,
  routes = DEFAULT_ROUTES,
  onRouteChange,
  onRefresh,
  onOpenNewTab,
  projectId,
  projectTitle,
  collaborators = [],
  activeEditorName,
  onShare,
  onPublish,
  versions,
  activeTurnId,
  activeVersionNumber,
  activeVersionTurnId,
  onSelectVersion,
  isLiveAgentStreaming = false,
  className,
}: PreviewToolbarProps) {
  const [internalTab, setInternalTab] = React.useState<PreviewTab>('preview');
  const [internalViewMode, setInternalViewMode] = React.useState<DeviceViewMode>('desktop');
  const [internalRoute, setInternalRoute] = React.useState<string>(routes[0]?.path || '/');
  const [isShareModalOpen, setIsShareModalOpen] = React.useState(false);
  const [isRefreshing, setIsRefreshing] = React.useState(false);

  const activeTab = controlledTab ?? internalTab;
  const viewMode = controlledViewMode ?? internalViewMode;
  const currentRoute = controlledRoute ?? internalRoute;

  React.useEffect(() => {
    if (controlledRoute) setInternalRoute(controlledRoute);
  }, [controlledRoute]);

  const currentHeadVersion = React.useMemo(() => {
    if (!versions?.length) return null;
    if (activeVersionTurnId) {
      return versions.find((v) => v.turn_id === activeVersionTurnId) || versions[versions.length - 1];
    }
    if (activeVersionNumber) {
      return versions.find((v) => v.version === activeVersionNumber) || versions[versions.length - 1];
    }
    return versions[versions.length - 1];
  }, [versions, activeVersionTurnId, activeVersionNumber]);

  const activeVersion = React.useMemo(() => {
    if (!versions?.length) return null;
    if (!activeTurnId) return currentHeadVersion;
    return versions.find((v) => v.turn_id === activeTurnId) || currentHeadVersion;
  }, [versions, activeTurnId, currentHeadVersion]);

  const isViewingOlderVersion = Boolean(
    activeTurnId && currentHeadVersion && activeVersion && activeVersion.turn_id !== currentHeadVersion.turn_id
  );

  const tabOptions = React.useMemo<TabOption<PreviewTab>[]>(
    () => [
      { value: 'preview', icon: <Globe size={13} className="shrink-0" />, tooltip: 'Preview' },
      { value: 'files', label: 'Files', icon: <FileText size={14} className="shrink-0" />, tooltip: 'Files' },
      { value: 'code', label: 'Code', icon: <Code2 size={14} className="shrink-0" />, tooltip: 'Code' },
      {
        value: 'agent',
        label: 'Live Agent',
        tooltip: 'Live Browser Agent Inspector',
        icon: (
          <div className="relative flex items-center justify-center">
            <Eye size={13} className="shrink-0 text-cyan-400" />
            {isLiveAgentStreaming && <span className="absolute -top-1 -right-1 size-1.5 rounded-full bg-cyan-400 animate-ping" />}
          </div>
        ),
      },
      { value: 'more', icon: <Box size={14} className="shrink-0" />, tooltip: 'More options', disabled: true },
    ],
    [isLiveAgentStreaming]
  );

  const handleTabChange = (tab: PreviewTab) => {
    if (tab === 'more') return;
    setInternalTab(tab);
    onTabChange?.(tab);
  };

  const toggleViewMode = () => {
    const next = viewMode === 'desktop' ? 'mobile' : 'desktop';
    setInternalViewMode(next);
    onViewModeChange?.(next);
  };

  const handleSelectRoute = (path: string) => {
    setInternalRoute(path);
    onRouteChange?.(path);
  };

  const handleRefreshClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsRefreshing(true);
    if (onRefresh) {
      onRefresh();
    } else {
      document.querySelectorAll('iframe').forEach((iframe) => {
        try {
          iframe.contentWindow?.postMessage({ type: 'refresh' }, '*');
        } catch {}
      });
    }
    setTimeout(() => setIsRefreshing(false), 600);
  };

  const handleOpenInNewTab = () => {
    if (onOpenNewTab) {
      onOpenNewTab();
      return;
    }
    const iframe = Array.from(document.querySelectorAll('iframe')).find((el) => el.src && !el.src.startsWith('about:blank'));
    if (iframe?.src) {
      window.open(iframe.src, '_blank');
      return;
    }
    window.open(
      `/preview-render/latest${currentRoute && currentRoute !== '/' ? `?route=${encodeURIComponent(currentRoute)}` : ''}`,
      '_blank'
    );
  };

  const middleTitle = TAB_TITLES[activeTab];

  return (
    <div
      className={cn(
        'h-12 border-b border-white/[0.07] bg-gradient-to-b from-[#0C1018] to-[#07090F] px-3.5 flex items-center justify-between shrink-0 select-none gap-2 text-sm shadow-[0_4px_16px_rgba(0,0,0,0.4),inset_0_1px_0_rgba(255,255,255,0.08)]',
        className
      )}
    >
      <div className="flex items-center gap-1.5 shrink-0">
        {leftActions}
        <CommonTabs<PreviewTab> value={activeTab} onChange={handleTabChange} options={tabOptions} />
        {versions && versions.length > 1 && (
          <PreviewVersionMenu
            versions={versions}
            activeTurnId={activeTurnId}
            currentHeadVersion={currentHeadVersion}
            activeVersion={activeVersion}
            isViewingOlderVersion={isViewingOlderVersion}
            onSelectVersion={onSelectVersion}
          />
        )}
      </div>

      {activeTab === 'preview' ? (
        <div className="flex items-center gap-2 justify-center flex-1 min-w-0 max-w-md mx-auto">
          <ToolbarIconButton
            title={viewMode === 'desktop' ? 'Switch to mobile view' : 'Switch to desktop view'}
            icon={viewMode === 'desktop' ? <Monitor size={15} /> : <Smartphone size={15} />}
            onClick={toggleViewMode}
          />
          <PreviewRouteSelect
            currentRoute={currentRoute}
            routes={routes}
            isRefreshing={isRefreshing}
            onSelectRoute={handleSelectRoute}
            onRefreshClick={handleRefreshClick}
          />
          <ToolbarIconButton title="Open in new tab" icon={<ExternalLink size={14} />} onClick={handleOpenInNewTab} />
        </div>
      ) : middleTitle ? (
        <div className="flex items-center justify-center flex-1 min-w-0">
          <span className="text-xs font-medium text-neutral-300">{middleTitle}</span>
        </div>
      ) : (
        <div className="flex-1" />
      )}

      <div className="flex items-center gap-2 shrink-0">
        {activeEditorName && (
          <Badge variant="outline" className="hidden md:inline-flex h-6.5 px-2.5 gap-1.5 border-cyan-400/25 bg-cyan-500/10 text-[11px] font-medium text-cyan-300 shrink-0">
            <span className="size-1.5 rounded-full bg-cyan-400 animate-pulse" />
            <span className="max-w-28 truncate">{activeEditorName} editing</span>
          </Badge>
        )}

        {collaborators.length > 0 && <CollaboratorAvatars members={collaborators} maxVisible={3} className="hidden sm:flex mr-0.5" />}

        {activeTab === 'preview' ? (
          <>
            <ShareExportPopup
              open={isShareModalOpen}
              onOpenChange={(nextOpen) => {
                setIsShareModalOpen(nextOpen);
                if (nextOpen) onShare?.();
              }}
              projectId={projectId}
              projectTitle={projectTitle}
              activeTurnId={activeTurnId}
              collaborators={collaborators}
              trigger={
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  className={cn(
                    'group h-7.5 px-3.5 bg-gradient-to-b from-[#141926] to-[#0E121B] hover:from-[#192030] hover:to-[#121723] text-neutral-200 hover:text-white border border-white/[0.08] text-xs font-medium rounded-full transition-all cursor-pointer shadow-[0_2px_6px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.12),inset_0_-1px_0_rgba(0,0,0,0.35)] active:scale-95 select-none gap-1.5',
                    isShareModalOpen && 'border-cyan-500/40 text-white ring-1 ring-cyan-500/30'
                  )}
                >
                  <Share2 size={13} className="shrink-0 text-neutral-400 group-hover:text-white" />
                  <span>Share</span>
                </Button>
              }
            />
            <Button type="button" variant="gradient" size="xs" onClick={onPublish} className="h-7.5 px-4.5 rounded-full select-none">
              Publish
            </Button>
          </>
        ) : (
          <>
            {activeTab === 'code' && (
              <Badge variant="outline" className="h-6 px-2.5 text-[11px] font-mono text-neutral-400 bg-white/[0.04] border-white/[0.08]">
                Read only
              </Badge>
            )}
            <ToolbarIconButton title="Back to preview" icon={<X size={15} />} onClick={() => handleTabChange('preview')} />
          </>
        )}

        {rightActions}
      </div>
    </div>
  );
}

export default PreviewToolbar;
