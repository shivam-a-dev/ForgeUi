'use client';

import * as React from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Copy, Plug, RefreshCw } from 'lucide-react';
import {
  getProjectMcpConfig,
  ProjectMcpConfig,
  rotateProjectMcpToken,
} from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { CommonCard } from '@/components/ui/common-card';
import { CommonCollapsible } from '@/components/ui/common-collapsible';
import { CommonLoader } from '@/components/ui/common-loader';
import { CommonTabs, TabOption } from '@/components/ui/common-tabs';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from 'cn';

type McpClientKind = 'antigravity' | 'cursor';

const CLIENT_TABS: TabOption<McpClientKind>[] = [
  { value: 'antigravity', label: 'Antigravity' },
  { value: 'cursor', label: 'Cursor' },
];

const CLIENT_CONFIG_PATHS: Record<McpClientKind, string> = {
  antigravity: '~/.gemini/config/mcp_config.json',
  cursor: '.cursor/mcp.json',
};

export interface McpExportCardProps {
  projectId?: string;
  canRotate?: boolean;
  onNotice?: (text: string, type?: 'ok' | 'err') => void;
}

export function McpExportCard({
  projectId,
  canRotate = true,
  onNotice,
}: McpExportCardProps) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = React.useState(false);
  const [clientKind, setClientKind] = React.useState<McpClientKind>('antigravity');
  const [copied, setCopied] = React.useState(false);
  const [rotating, setRotating] = React.useState(false);

  const { data, isLoading, error } = useQuery<ProjectMcpConfig>({
    queryKey: ['project-mcp', projectId],
    queryFn: () => getProjectMcpConfig(projectId!),
    enabled: Boolean(projectId) && expanded,
    staleTime: 60 * 1000,
  });

  const activeJsonText = React.useMemo(() => {
    if (!data) return '';
    const payload =
      clientKind === 'antigravity' ? data.antigravity_config : data.cursor_config;
    return JSON.stringify(payload, null, 2);
  }, [data, clientKind]);

  const handleCopyConfig = async () => {
    if (!activeJsonText) return;
    try {
      await navigator.clipboard?.writeText(activeJsonText);
      setCopied(true);
      onNotice?.(`Copied ${clientKind === 'antigravity' ? 'Antigravity' : 'Cursor'} MCP config`);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      onNotice?.('Could not copy to clipboard', 'err');
    }
  };

  const handleRotate = async () => {
    if (!projectId || rotating) return;
    setRotating(true);
    try {
      const updated = await rotateProjectMcpToken(projectId);
      queryClient.setQueryData(['project-mcp', projectId], updated);
      onNotice?.('Rotated MCP token — previous links revoked');
    } catch (err) {
      onNotice?.(err instanceof Error ? err.message : 'Failed to rotate MCP token', 'err');
    } finally {
      setRotating(false);
    }
  };

  return (
    <CommonCard
      size="sm"
      className="rounded-xl bg-[#0B0F1A] ring-1 ring-white/[0.08] hover:ring-white/[0.14] py-0 gap-0 transition-all"
      contentClassName="px-3.5 py-1"
    >
      <CommonCollapsible
        open={expanded}
        onOpenChange={setExpanded}
        triggerClassName="py-2.5"
        title={
          <span className="flex items-center gap-3 min-w-0 text-left">
            <span className="size-9 rounded-xl border bg-violet-500/15 border-violet-400/25 text-violet-300 flex items-center justify-center shrink-0">
              <Plug className="size-4" />
            </span>
            <span className="block min-w-0">
              <span className="flex items-center gap-1.5">
                <span className="text-xs font-semibold text-white">Connect via MCP</span>
                <Badge
                  variant="outline"
                  className="h-4.5 px-1.5 text-[10px] font-mono border-white/[0.08] bg-white/[0.04] text-violet-300"
                >
                  Streamable HTTP
                </Badge>
              </span>
              <span className="mt-0.5 block text-[11px] text-neutral-400 font-normal truncate">
                Expose files &amp; design tokens to Cursor or Antigravity ($0 cost).
              </span>
            </span>
          </span>
        }
        summary={expanded ? 'Hide' : 'Setup'}
        contentClassName="space-y-3 pt-1 pb-3.5 border-t border-white/[0.06]"
      >
        {!projectId ? (
          <p className="text-[11px] text-neutral-400 pt-1">
            Open a generated project first to copy its MCP server config.
          </p>
        ) : isLoading ? (
          <CommonLoader
            useLogo={false}
            centered={false}
            size="sm"
            label="Preparing MCP server endpoint..."
            className="py-4 justify-center"
          />
        ) : error ? (
          <p className="text-[11px] text-rose-300 pt-1">
            {error instanceof Error ? error.message : 'Failed to load MCP endpoint config.'}
          </p>
        ) : data ? (
          <>
            <div className="flex items-center justify-between gap-2 pt-2">
              <CommonTabs
                variant="segmented"
                value={clientKind}
                onChange={setClientKind}
                options={CLIENT_TABS}
                className="w-auto"
              />
              <div className="flex items-center gap-1.5">
                {canRotate && (
                  <Tooltip title="Rotate token (revokes previous MCP URL)" side="top">
                    <Button
                      type="button"
                      variant="outline"
                      size="icon-xs"
                      disabled={rotating}
                      onClick={handleRotate}
                      className="size-7.5 rounded-lg bg-[#141A29] border-white/[0.1] text-neutral-300 hover:text-white"
                    >
                      <RefreshCw className={cn('size-3', rotating && 'animate-spin')} />
                    </Button>
                  </Tooltip>
                )}
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  onClick={handleCopyConfig}
                  className={cn(
                    'h-7.5 px-2.5 rounded-lg text-[11px] font-medium gap-1',
                    copied
                      ? 'bg-emerald-500/15 border-emerald-400/35 text-emerald-300'
                      : 'bg-[#141A29] border-white/[0.1] text-white hover:bg-[#1B2336]'
                  )}
                >
                  {copied ? <Check className="size-3" /> : <Copy className="size-3" />}
                  <span>{copied ? 'Copied' : 'Copy JSON'}</span>
                </Button>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[10px] font-mono text-neutral-400">
                <span>Paste into {CLIENT_CONFIG_PATHS[clientKind]}</span>
                <span className="text-neutral-500">Token {data.token_masked}</span>
              </div>
              <pre className="rounded-xl border border-white/[0.08] bg-[#060911] p-2.5 text-[10.5px] leading-relaxed font-mono text-cyan-200 overflow-x-auto max-h-40">
                {activeJsonText}
              </pre>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {data.tools.map((tool) => (
                <Badge
                  key={tool.name}
                  variant="outline"
                  className="h-5 px-2 text-[10px] font-mono border-white/[0.08] bg-white/[0.03] text-neutral-300"
                >
                  {tool.name}
                </Badge>
              ))}
            </div>
          </>
        ) : null}
      </CommonCollapsible>
    </CommonCard>
  );
}
