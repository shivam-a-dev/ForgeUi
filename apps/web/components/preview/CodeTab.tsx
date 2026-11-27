// components/preview/CodeTab.tsx
'use client';

import * as React from 'react';
import {
  ChevronRight,
  ChevronDown,
  Folder,
  FolderOpen,
  FileCode,
  FileCode2,
  FileText,
  FileImage,
  Settings,
  Copy,
  Check,
  Download,
  Braces,
  Hash,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from '@/components/ui/collapsible';
import FileExplorerSearch from '@/components/preview/FileExplorerSearch';
import CodeViewer from '@/components/preview/CodeViewer';
import { cn } from 'cn';
import {
  buildVirtualProjectFiles,
  buildFileTree,
  filterFileTree,
  VirtualTreeNode,
} from '@/lib/virtualProject';

interface CodeTabProps {
  reactCode: string;
  generatedFiles?: Record<string, string> | null;
  generatedDependencies?: Record<string, string> | null;
  projectTitle?: string;
  initialFile?: string;
  onClose?: () => void;
}

/**
 * Custom file icon based on file extension
 */
function getFileIcon(name: string) {
  if (name.endsWith('.tsx') || name.endsWith('.jsx')) {
    return <FileCode size={14} className="text-sky-400 shrink-0" />;
  }
  if (name.endsWith('.ts') || name.endsWith('.js')) {
    return <FileCode2 size={14} className="text-blue-400 shrink-0" />;
  }
  if (name.endsWith('.json')) {
    return <Braces size={13} className="text-amber-400 shrink-0" />;
  }
  if (name.endsWith('.css')) {
    return <Hash size={13} className="text-pink-400 shrink-0" />;
  }
  if (name.endsWith('.ico') || name.endsWith('.png') || name.endsWith('.svg')) {
    return <FileImage size={13} className="text-emerald-400 shrink-0" />;
  }
  if (name.startsWith('.') || name.includes('config') || name.endsWith('.lock')) {
    return <Settings size={13} className="text-neutral-400 shrink-0" />;
  }
  return <FileText size={13} className="text-neutral-400 shrink-0" />;
}

export default function CodeTab({
  reactCode,
  generatedFiles,
  generatedDependencies,
  projectTitle = 'ForgeUI Prototype',
  initialFile = '/src/App.tsx',
  onClose,
}: CodeTabProps) {
  const [activeFile, setActiveFile] = React.useState<string>(initialFile);
  const [searchQuery, setSearchQuery] = React.useState('');
  const [isCopied, setIsCopied] = React.useState(false);

  // Expanded folders state
  const [expandedFolders, setExpandedFolders] = React.useState<Set<string>>(
    new Set(['/.forge', '/src', '/public', '/src/components'])
  );

  // Build project files
  const files = React.useMemo(() => {
    return buildVirtualProjectFiles(reactCode, projectTitle, generatedFiles, generatedDependencies);
  }, [reactCode, projectTitle, generatedFiles, generatedDependencies]);

  // Build hierarchical file tree
  const fileTree = React.useMemo(() => {
    const rawTree = buildFileTree(files);
    return filterFileTree(rawTree, searchQuery);
  }, [files, searchQuery]);

  // Handle individual folder open change
  const handleFolderOpenChange = (path: string, isOpen: boolean) => {
    setExpandedFolders((prev) => {
      const next = new Set(prev);
      if (isOpen) {
        next.add(path);
      } else {
        next.delete(path);
      }
      return next;
    });
  };

  // Toggle all folders
  const toggleAllFolders = () => {
    if (expandedFolders.size > 0) {
      setExpandedFolders(new Set());
    } else {
      const allFolderPaths = new Set<string>();
      const collect = (nodes: VirtualTreeNode[]) => {
        nodes.forEach((n) => {
          if (n.type === 'folder') {
            allFolderPaths.add(n.path);
            if (n.children) collect(n.children);
          }
        });
      };
      collect(fileTree);
      setExpandedFolders(allFolderPaths);
    }
  };

  // Select file
  const handleSelectFile = (path: string) => {
    setActiveFile(path);
  };

  // Copy current code
  const handleCopyCode = () => {
    const content = files[activeFile] || '';
    if (navigator.clipboard) {
      navigator.clipboard.writeText(content);
      setIsCopied(true);
      setTimeout(() => setIsCopied(false), 1500);
    }
  };

  // Download active file
  const handleDownload = () => {
    const content = files[activeFile] || '';
    const fileName = activeFile.split('/').pop() || 'file.txt';
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  // Recursive tree node renderer using shadcn Collapsible and Button
  const renderTreeNode = (node: VirtualTreeNode, depth = 0) => {
    const isFolder = node.type === 'folder';
    const isExpanded = expandedFolders.has(node.path) || Boolean(searchQuery.trim());
    const isSelected = activeFile === node.path;

    if (isFolder) {
      return (
        <Collapsible
          key={node.path}
          open={isExpanded}
          onOpenChange={(open) => handleFolderOpenChange(node.path, open)}
          className="w-full flex flex-col select-none"
        >
          <CollapsibleTrigger
            render={
              <Button
                type="button"
                variant="ghost"
                size="xs"
                className="flex items-center gap-1.5 py-1 px-2 text-xs text-neutral-300 hover:text-white hover:bg-white/[0.04] aria-expanded:bg-transparent aria-expanded:text-neutral-200 rounded-md transition-colors w-full text-left justify-start cursor-pointer group h-7 font-normal"
                style={{ paddingLeft: `${Math.max(depth * 14 + 6, 6)}px` }}
              >
                <span className="text-neutral-500 group-hover:text-neutral-300 shrink-0">
                  {isExpanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                </span>
                <span className="text-neutral-400 group-hover:text-neutral-300 shrink-0">
                  {isExpanded ? <FolderOpen size={13} /> : <Folder size={13} />}
                </span>
                <span className="truncate font-mono tracking-tight text-[12px]">{node.name}</span>
              </Button>
            }
          />

          <CollapsibleContent className="flex flex-col">
            {node.children && node.children.map((child) => renderTreeNode(child, depth + 1))}
          </CollapsibleContent>
        </Collapsible>
      );
    }

    return (
      <Button
        key={node.path}
        type="button"
        variant="ghost"
        size="xs"
        onClick={() => handleSelectFile(node.path)}
        className={cn(
          'flex items-center gap-1.5 py-1 px-2 text-xs rounded-md transition-colors w-full text-left justify-start cursor-pointer group select-none font-normal h-7 aria-expanded:bg-transparent',
          isSelected
            ? 'bg-[#23252a] text-white font-medium shadow-xs hover:bg-[#282a30] hover:text-white'
            : 'text-neutral-400 hover:text-neutral-200 hover:bg-white/[0.03]'
        )}
        style={{ paddingLeft: `${Math.max(depth * 14 + 18, 18)}px` }}
      >
        {getFileIcon(node.name)}
        <span className="truncate font-mono tracking-tight text-[12px]">{node.name}</span>
      </Button>
    );
  };

  return (
    <div className="h-full w-full flex bg-[#141517] text-neutral-200 overflow-hidden select-none">
      {/* LEFT SIDEBAR: File Tree Explorer */}
      <div className="w-60 shrink-0 h-full border-r border-white/[0.08] bg-[#141517] flex flex-col">
        {/* Search & Collapse header using FileExplorerSearch */}
        <div className="p-2 border-b border-white/[0.06]">
          <FileExplorerSearch
            value={searchQuery}
            onChange={setSearchQuery}
            onClear={() => setSearchQuery('')}
            isAllExpanded={expandedFolders.size > 0}
            onToggleExpandAll={toggleAllFolders}
          />
        </div>

        {/* Tree container wrapped in shadcn ScrollArea */}
        <ScrollArea className="flex-1 p-1.5">
          <div className="space-y-0.5">
            {fileTree.length > 0 ? (
              fileTree.map((node) => renderTreeNode(node, 0))
            ) : (
              <div className="py-8 text-center text-xs text-neutral-500 font-mono">
                No matching files
              </div>
            )}
          </div>
        </ScrollArea>
      </div>

      {/* RIGHT PANE: Code Editor & Subheader */}
      <div className="flex-1 h-full flex flex-col min-w-0 bg-[#17181b]">
        {/* Subheader bar */}
        <div className="h-9 border-b border-white/[0.08] bg-[#141517] px-3 flex items-center justify-between shrink-0">
          {/* Active file tab pill using shadcn Badge */}
          <div className="flex items-center gap-2">
            <Badge
              variant="outline"
              className="h-6 px-2.5 bg-[#1b1d20] border-white/[0.08] text-xs font-mono text-neutral-200 shadow-xs flex items-center gap-1.5 rounded-md"
            >
              {getFileIcon(activeFile)}
              <span className="text-[12px]">
                {activeFile.startsWith('/') ? activeFile.slice(1) : activeFile}
              </span>
            </Badge>
          </div>

          {/* Action buttons on right */}
          <div className="flex items-center gap-1">
            {/* Copy code button */}
            <Tooltip title={isCopied ? 'Copied!' : 'Copy code'}>
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={handleCopyCode}
                className="h-7 px-2 text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.06] rounded-md transition-colors gap-1.5 text-xs cursor-pointer"
              >
                {isCopied ? (
                  <Check size={13} className="text-emerald-400" />
                ) : (
                  <Copy size={13} />
                )}
                <span>{isCopied ? 'Copied' : 'Copy'}</span>
              </Button>
            </Tooltip>

            {/* Download file button */}
            <Tooltip title="Download file">
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={handleDownload}
                className="h-7 px-2.5 text-neutral-300 hover:text-white hover:bg-white/[0.06] rounded-md transition-colors gap-1.5 text-xs font-medium cursor-pointer"
              >
                <Download size={13} />
                <span>Download</span>
              </Button>
            </Tooltip>
          </div>
        </div>

        {/* Code Viewer View powered by 100% local CodeMirror (Zero network calls / zero jsdelivr requests) */}
        <div className="flex-1 min-h-0 w-full overflow-hidden relative">
          <CodeViewer
            code={files[activeFile] || ''}
            filePath={activeFile}
          />
        </div>
      </div>
    </div>
  );
}
