'use client';

import * as React from 'react';
import {
  Globe,
  FileText,
  Code2,
  Box,
  Monitor,
  Smartphone,
  RotateCw,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Search,
  Check,
  X,
  Share2,
  History,
  Eye,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { CommonDropdown } from '@/components/ui/common-dropdown';
import { CommonTabs } from '@/components/ui/common-tabs';
import { ShareExportPopup } from '@/components/preview/ShareExportModal';
import { CollaboratorAvatars } from '@/components/preview/CollaboratorAvatars';
import { ProjectMemberView } from '@/hooks/useProjectCollaboration';
import { ProjectVersion } from '@/lib/types';
import { cn } from 'cn';

export type PreviewTab = 'preview' | 'files' | 'code' | 'agent' | 'more';

export type DeviceViewMode = 'desktop' | 'mobile';

export interface RouteOption {
  path: string;
  label?: string;
  hasInspect?: boolean;
}

const DEFAULT_ROUTES: RouteOption[] = [
  { path: '/', label: 'Overview', hasInspect: true },
];

/** Common button component for toolbar icon actions (Desktop/Mobile view, Open new tab) */
interface ToolbarIconButtonProps {
  title: string;
  icon: React.ReactNode;
  onClick?: () => void;
  className?: string;
}

function ToolbarIconButton({
  title,
  icon,
  onClick,
  className,
}: ToolbarIconButtonProps) {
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
  /** Optional slot for action buttons on the far left (e.g. expand sidebar/chat) */
  leftActions?: React.ReactNode;
  /** Optional slot for action buttons on the far right (e.g. collapse preview) */
  rightActions?: React.ReactNode;

  /** Active tab */
  activeTab?: PreviewTab;
  /** Callback on tab change */
  onTabChange?: (tab: PreviewTab) => void;

  /** Device view mode (desktop or mobile) */
  viewMode?: DeviceViewMode;
  /** Callback on device view mode change */
  onViewModeChange?: (mode: DeviceViewMode) => void;

  /** Current selected route */
  currentRoute?: string;
  /** Available routes for the dropdown */
  routes?: RouteOption[];
  /** Callback when route changes */
  onRouteChange?: (route: string) => void;

  /** Callback on preview refresh button click */
  onRefresh?: () => void;
  /** Callback on open in new tab button click */
  onOpenNewTab?: () => void;

  /** Project identifier used for shareable viewer URLs */
  projectId?: string;
  /** Project display title shown inside the Share & Export modal */
  projectTitle?: string;
  /** Project owner + collaborators with real-time presence status */
  collaborators?: ProjectMemberView[];
  /** Name of another collaborator currently generating UI changes */
  activeEditorName?: string | null;

  /** Callback on share button click */
  onShare?: () => void;
  /** Callback on publish button click */
  onPublish?: () => void;

  /** Generation versions history */
  versions?: ProjectVersion[];
  /** Currently selected historical turn ID (null = current active version) */
  activeTurnId?: string | null;
  /** Currently active version number on the backend (tracks restored versions like v2 without minting v4) */
  activeVersionNumber?: number | null;
  /** Turn ID of the currently active version on the backend */
  activeVersionTurnId?: string | null;
  /** Callback when user selects a version from history */
  onSelectVersion?: (turnId: string | null) => void;

  /** Whether the browser agent is actively streaming live frames */
  isLiveAgentStreaming?: boolean;

  /** Additional className */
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
  // Internal state when uncontrolled
  const [internalTab, setInternalTab] = React.useState<PreviewTab>('preview');
  const [internalViewMode, setInternalViewMode] = React.useState<DeviceViewMode>('desktop');
  const [internalRoute, setInternalRoute] = React.useState<string>(routes[0]?.path || '/');
  const [isVersionDropdownOpen, setIsVersionDropdownOpen] = React.useState(false);
  const [isShareModalOpen, setIsShareModalOpen] = React.useState(false);

  const activeTab = controlledTab ?? internalTab;
  const viewMode = controlledViewMode ?? internalViewMode;
  const currentRoute = controlledRoute ?? internalRoute;

  const currentHeadVersion = React.useMemo(() => {
    if (!versions || versions.length === 0) return null;
    if (activeVersionTurnId) {
      return versions.find((v) => v.turn_id === activeVersionTurnId) || versions[versions.length - 1];
    }
    if (activeVersionNumber) {
      return versions.find((v) => v.version === activeVersionNumber) || versions[versions.length - 1];
    }
    return versions[versions.length - 1];
  }, [versions, activeVersionTurnId, activeVersionNumber]);

  const activeVersion = React.useMemo(() => {
    if (!versions || versions.length === 0) return null;
    if (!activeTurnId) return currentHeadVersion;
    return versions.find((v) => v.turn_id === activeTurnId) || currentHeadVersion;
  }, [versions, activeTurnId, currentHeadVersion]);

  const isViewingOlderVersion = Boolean(
    activeTurnId &&
    currentHeadVersion &&
    activeVersion &&
    activeVersion.turn_id !== currentHeadVersion.turn_id
  );

  const handleTabChange = (tab: PreviewTab) => {
    if (tab === 'more') return; // User requested: keep more as empty for now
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
    setIsRouteDropdownOpen(false);
    setSearchQuery('');
  };

  // Route dropdown state via CommonDropdown
  const [isRouteDropdownOpen, setIsRouteDropdownOpen] = React.useState(false);
  const [searchQuery, setSearchQuery] = React.useState('');
  const [isRefreshing, setIsRefreshing] = React.useState(false);

  React.useEffect(() => {
    if (controlledRoute) {
      setInternalRoute(controlledRoute);
    }
  }, [controlledRoute]);

  const handleDropdownOpenChange = (open: boolean) => {
    setIsRouteDropdownOpen(open);
    setSearchQuery('');
  };

  const handleRefreshClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsRefreshing(true);
    if (onRefresh) {
      onRefresh();
    } else {
      const iframes = document.querySelectorAll('iframe');
      iframes.forEach((iframe) => {
        try {
          iframe.contentWindow?.postMessage({ type: 'refresh' }, '*');
        } catch (_) {}
      });
    }
    setTimeout(() => setIsRefreshing(false), 600);
  };

  const handleOpenInNewTab = () => {
    if (onOpenNewTab) {
      onOpenNewTab();
      return;
    }
    const iframes = document.querySelectorAll('iframe');
    for (const iframe of Array.from(iframes)) {
      if (iframe.src && !iframe.src.startsWith('about:blank')) {
        window.open(iframe.src, '_blank');
        return;
      }
    }
    window.open(
      `/preview-render/latest${currentRoute && currentRoute !== '/' ? `?route=${encodeURIComponent(currentRoute)}` : ''}`,
      '_blank'
    );
  };

  return (
    <div
      className={cn(
        'h-12 border-b border-white/[0.07] bg-gradient-to-b from-[#0C1018] to-[#07090F] px-3.5 flex items-center justify-between shrink-0 select-none gap-2 text-sm shadow-[0_4px_16px_rgba(0,0,0,0.4),inset_0_1px_0_rgba(255,255,255,0.08)]',
        className
      )}
    >
      {/* LEFT SECTION: Collapsed actions + Segmented Tabs + Version History */}
      <div className="flex items-center gap-1.5 shrink-0">
        {leftActions}

        {/* Segmented Control using CommonTabs wrapper over shadcn Tabs */}
        <CommonTabs<PreviewTab>
          value={activeTab}
          onChange={handleTabChange}
          options={[
            {
              value: 'preview',
              icon: <Globe size={13} className="shrink-0" />,
              tooltip: 'Preview',
            },
            {
              value: 'files',
              label: 'Files',
              icon: <FileText size={14} className="shrink-0" />,
              tooltip: 'Files',
            },
            {
              value: 'code',
              label: 'Code',
              icon: <Code2 size={14} className="shrink-0" />,
              tooltip: 'Code',
            },
            {
              value: 'agent',
              label: 'Live Agent',
              icon: (
                <div className="relative flex items-center justify-center">
                  <Eye size={13} className="shrink-0 text-cyan-400" />
                  {isLiveAgentStreaming && (
                    <span className="absolute -top-1 -right-1 size-1.5 rounded-full bg-cyan-400 animate-ping" />
                  )}
                </div>
              ),
              tooltip: 'Live Browser Agent Inspector',
            },
            {
              value: 'more',
              icon: <Box size={14} className="shrink-0" />,
              tooltip: 'More options',
              disabled: true,
            },
          ]}
        />


        {/* Version History Dropdown (if multiple versions exist) */}
        {versions && versions.length > 1 && (
          <div className="flex items-center gap-1 ml-1">
            <CommonDropdown
              open={isVersionDropdownOpen}
              onOpenChange={setIsVersionDropdownOpen}
              value={activeTurnId || 'latest'}
              onChange={(val) => {
                onSelectVersion?.(val === 'latest' ? null : val);
                setIsVersionDropdownOpen(false);
              }}
              options={[
                {
                  value: 'latest',
                  label: `v${currentHeadVersion?.version ?? versions.length} (Active)`,
                },
                ...versions.slice().reverse().map((v) => ({
                  value: v.turn_id,
                  label: `v${v.version}: ${v.user_prompt ? (v.user_prompt.length > 22 ? v.user_prompt.slice(0, 22) + '…' : v.user_prompt) : 'Generation'}`,
                })),
              ]}
              side="bottom"
              align="start"
              sideOffset={6}
              contentClassName="w-60 p-1.5 bg-[#0E131F] border border-[#1A2338] rounded-2xl shadow-2xl backdrop-blur-md z-50 outline-none text-xs font-mono"
              itemClassName="px-2.5 py-1.5 rounded-xl text-xs text-neutral-300 hover:text-white hover:bg-[#151D2E] group cursor-pointer"
              trigger={
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  className={cn(
                    'h-7.5 px-2.5 bg-gradient-to-b from-[#0A0D15] to-[#06080E] hover:from-[#0F1422] hover:to-[#090D16] text-neutral-200 text-xs flex items-center gap-1.5 rounded-lg border border-white/[0.08] transition-all cursor-pointer',
                    isViewingOlderVersion && 'border-amber-500/40 text-amber-300 ring-1 ring-amber-500/30'
                  )}
                  title="Generation Version History"
                >
                  <History size={13} className={isViewingOlderVersion ? 'text-amber-400' : 'text-neutral-400'} />
                  <span className="font-mono text-xs font-medium">
                    {isViewingOlderVersion ? `v${activeVersion?.version}` : `v${currentHeadVersion?.version ?? versions.length}`}
                  </span>
                  {isViewingOlderVersion && (
                    <span className="text-[10px] text-amber-400/90 font-sans hidden sm:inline">(History)</span>
                  )}
                  <ChevronDown size={11} className="text-neutral-400 shrink-0" />
                </Button>
              }
            />

            {isViewingOlderVersion && (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={() => onSelectVersion?.(null)}
                className="h-7 px-2 text-[11px] bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 border border-amber-500/30 rounded-lg cursor-pointer"
                title="Return to latest generation"
              >
                Latest
              </Button>
            )}
          </div>
        )}
      </div>

      {/* MIDDLE SECTION: Visible controls based on activeTab */}
      {activeTab === 'preview' ? (
        <div className="flex items-center gap-2 justify-center flex-1 min-w-0 max-w-md mx-auto">
          {/* 1. Desktop / Mobile view toggle */}
          <ToolbarIconButton
            title={viewMode === 'desktop' ? 'Switch to mobile view' : 'Switch to desktop view'}
            icon={viewMode === 'desktop' ? <Monitor size={15} /> : <Smartphone size={15} />}
            onClick={toggleViewMode}
          />

          {/* 2. Route Dropdown Pill & Popover via CommonDropdown */}
          <CommonDropdown
            open={isRouteDropdownOpen}
            onOpenChange={handleDropdownOpenChange}
            value={currentRoute}
            onChange={handleSelectRoute}
            searchable
            searchQuery={searchQuery}
            onSearchChange={setSearchQuery}
            searchPlaceholder="Search routes..."
            onSearchSubmit={(val) =>
              handleSelectRoute(val.startsWith('/') ? val : `/${val}`)
            }
            checkPlacement="left"
            options={routes.map((route) => ({
              value: route.path,
              label: (
                <div className="flex items-center justify-between w-full gap-2">
                  <span className="font-sans text-xs text-neutral-200">{route.label || route.path}</span>
                  <span className="font-mono text-[11px] text-neutral-500">{route.path}</span>
                </div>
              ),
              endIcon: route.hasInspect ? <Search size={12} /> : undefined,
            }))}
            filterOption={(opt, q) => {
              if (!q) return true;
              const term = q.toLowerCase();
              const valStr = String(opt.value).toLowerCase();
              const matchingRoute = routes.find((r) => r.path === opt.value);
              const labelStr = (matchingRoute?.label || '').toLowerCase();
              return valStr.includes(term) || labelStr.includes(term);
            }}
            side="bottom"
            align="center"
            sideOffset={6}
            contentClassName="w-60 p-1.5 bg-[#0E131F] border border-[#1A2338] rounded-2xl shadow-2xl backdrop-blur-md z-50 outline-none font-mono text-xs"
            itemClassName="px-2.5 py-1.5 rounded-xl text-xs font-mono text-neutral-300 hover:text-white hover:bg-[#151D2E] group cursor-pointer"
            trigger={
              <Button
                type="button"
                variant="outline"
                size="xs"
                className={cn(
                  'h-7.5 px-3 bg-gradient-to-b from-[#0A0D15] to-[#06080E] hover:from-[#0F1422] hover:to-[#090D16] text-neutral-200 text-xs font-mono flex items-center gap-2 rounded-full cursor-pointer transition-all border border-white/[0.08] shadow-[inset_0_2px_5px_rgba(0,0,0,0.7),0_1px_1px_rgba(255,255,255,0.06)] select-none',
                  'aria-expanded:bg-[#111726] aria-expanded:text-white aria-expanded:border-cyan-500/40 aria-expanded:ring-1 aria-expanded:ring-cyan-500/30',
                  'data-popup-open:bg-[#111726] data-popup-open:text-white data-popup-open:border-cyan-500/40 data-popup-open:ring-1 data-popup-open:ring-cyan-500/30',
                  'active:bg-[#111726] active:text-white',
                  isRouteDropdownOpen && 'bg-[#111726] text-white ring-1 ring-cyan-500/30'
                )}
              >
                {/* Refresh button */}
                <span
                  role="button"
                  tabIndex={0}
                  onClick={handleRefreshClick}
                  title="Reload preview"
                  className="h-4 w-4 p-0 hover:bg-transparent text-neutral-400 hover:text-white shrink-0 inline-flex items-center justify-center cursor-pointer transition-colors"
                >
                  <RotateCw
                    size={12}
                    className={cn(
                      'transition-transform duration-500',
                      isRefreshing && 'animate-spin text-white'
                    )}
                  />
                </span>

                {/* Current Route */}
                <span className="font-mono text-neutral-200 tracking-tight">{currentRoute}</span>

                {/* Dropdown Chevron */}
                {isRouteDropdownOpen ? (
                  <ChevronUp size={12} className="text-neutral-400 shrink-0" />
                ) : (
                  <ChevronDown size={12} className="text-neutral-400 shrink-0" />
                )}
              </Button>
            }
          />

          {/* 3. Open in new tab */}
          <ToolbarIconButton
            title="Open in new tab"
            icon={<ExternalLink size={14} />}
            onClick={handleOpenInNewTab}
          />
        </div>
      ) : activeTab === 'code' || activeTab === 'files' || activeTab === 'agent' ? (
        <div className="flex items-center justify-center flex-1 min-w-0">
          <span className="text-xs font-medium text-neutral-300">
            {activeTab === 'code' ? 'Code' : activeTab === 'files' ? 'Files' : 'Live Agent Browser'}
          </span>
        </div>
      ) : (
        <div className="flex-1" />
      )}


      {/* RIGHT SECTION: Collaborator Avatars + Mode-specific actions + Right actions */}
      <div className="flex items-center gap-2 shrink-0">
        {activeEditorName && (
          <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-cyan-500/10 border border-cyan-400/25 text-[11px] font-medium text-cyan-300 shrink-0">
            <span className="size-1.5 rounded-full bg-cyan-400 animate-pulse" />
            <span className="max-w-28 truncate">{activeEditorName} editing</span>
          </span>
        )}

        {collaborators.length > 0 && (
          <CollaboratorAvatars
            members={collaborators}
            maxVisible={3}
            className="hidden sm:flex mr-0.5"
          />
        )}

        {activeTab === 'preview' ? (
          <>
            {/* Share popup (Popover anchored to Share button) */}
            <ShareExportPopup
              open={isShareModalOpen}
              onOpenChange={(nextOpen) => {
                setIsShareModalOpen(nextOpen);
                if (nextOpen) onShare?.();
              }}
              projectId={projectId}
              projectTitle={projectTitle}
              collaborators={collaborators}
              trigger={
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  className={cn(
                    'group h-7.5 px-3.5 bg-gradient-to-b from-[#141926] to-[#0E121B] hover:from-[#192030] hover:to-[#121723] text-neutral-200 hover:text-white border border-white/[0.08] text-xs font-medium rounded-full transition-all cursor-pointer shadow-[0_2px_6px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.12),inset_0_-1px_0_rgba(0,0,0,0.35)] active:scale-95 select-none flex items-center gap-1.5',
                    isShareModalOpen && 'border-cyan-500/40 text-white ring-1 ring-cyan-500/30'
                  )}
                >
                  <Share2 size={13} className="shrink-0 text-neutral-400 group-hover:text-white" />
                  <span>Share</span>
                </Button>
              }
            />

            {/* Publish button */}
            <Button
              type="button"
              variant="gradient"
              size="xs"
              onClick={onPublish}
              className="h-7.5 px-4.5 rounded-full select-none"
            >
              Publish
            </Button>
          </>
        ) : (
          <>
            {/* Read only indicator pill (only shown in Code tab) */}
            {activeTab === 'code' && (
              <span className="text-[11px] font-mono text-neutral-400 bg-gradient-to-b from-white/[0.06] to-white/[0.02] px-2.5 py-0.5 rounded-full border border-white/[0.08] shadow-[0_1px_3px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.08)]">
                Read only
              </span>
            )}

            {/* Close button switching back to Preview */}
            <Tooltip title="Back to preview" side="bottom">
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={() => handleTabChange('preview')}
                className="size-7.5 p-0 rounded-lg text-neutral-400 hover:text-white bg-[#0F131D] hover:bg-[#161C2A] border border-white/[0.06] hover:border-white/[0.12] shadow-[0_2px_4px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.08)] active:translate-y-px active:shadow-none transition-all cursor-pointer"
              >
                <X size={15} />
              </Button>
            </Tooltip>
          </>
        )}

        {/* Additional right actions (e.g. collapse preview button) */}
        {rightActions}
      </div>
    </div>
  );
}

export default PreviewToolbar;
