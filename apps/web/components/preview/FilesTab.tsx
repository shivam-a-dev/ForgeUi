'use client';

import * as React from 'react';
import { UploadCloud, FileText } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useProjectFiles } from '@/hooks/useProjectFiles';
import { FilesHeader } from './files/FilesHeader';
import { CollectionsSection } from './files/CollectionsSection';
import { FilesFilterBar } from './files/FilesFilterBar';
import { FileCard } from './files/FileCard';
import { FileRow } from './files/FileRow';
import { FilesFloatingBar } from './files/FilesFloatingBar';
import { CreateCollectionDialog } from './files/CreateCollectionDialog';
import { AddFilesToCollectionDialog } from './files/AddFilesToCollectionDialog';
import { FilesSkeleton } from './files/FilesSkeleton';
import { ProjectCollection } from '@/lib/types';

const MAX_CHAT_FILES = 10;

interface FilesTabProps {
  projectId: string;
  onClose?: () => void;
  onAddToChat?: (filenames: string[]) => void;
}

export function FilesTab({ projectId, onAddToChat }: FilesTabProps) {
  const {
    files,
    filteredFiles,
    collections,
    counts,
    isLoading,
    searchQuery,
    setSearchQuery,
    categoryFilter,
    setCategoryFilter,
    activeCollectionId,
    setActiveCollectionId,
    viewMode,
    setViewMode,
    sortAsc,
    setSortAsc,
    selectedFilenames,
    toggleSelectFile,
    clearSelection,
    uploadFiles,
    deleteSelectedFiles,
    createCollection,
    deleteCollection,
    addSelectedToCollection,
    addFilesToCollection,
  } = useProjectFiles(projectId);

  const [isDialogOpen, setIsDialogOpen] = React.useState(false);
  const [targetCollectionForAdd, setTargetCollectionForAdd] = React.useState<ProjectCollection | null>(null);
  const [isDraggingOver, setIsDraggingOver] = React.useState(false);
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  // Drag and drop handlers
  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDraggingOver(true);
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setIsDraggingOver(false);
    if (e.dataTransfer.files?.length) {
      await uploadFiles(e.dataTransfer.files);
    }
  };

  return (
    <div
      onDragOver={handleDragOver}
      onDragLeave={() => setIsDraggingOver(false)}
      onDrop={handleDrop}
      className="w-full h-full flex flex-col bg-[#141517] text-white overflow-hidden relative select-none"
    >
      {/* Hidden File Input */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => {
          if (e.target.files) {
            uploadFiles(e.target.files);
            e.target.value = '';
          }
        }}
      />

      {/* Drag Overlay */}
      {isDraggingOver && (
        <div className="absolute inset-0 z-50 bg-blue-600/20 backdrop-blur-xs border-2 border-dashed border-blue-500 rounded-2xl flex flex-col items-center justify-center pointer-events-none">
          <UploadCloud size={48} className="text-blue-400 mb-2 animate-bounce" />
          <p className="text-base font-semibold text-white">Drop files to upload</p>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-6 md:p-8 space-y-6">
        <FilesHeader
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          suggestions={files.map((f) => f.name)}
          onUploadClick={() => fileInputRef.current?.click()}
          onCreateCollectionClick={() => setIsDialogOpen(true)}
        />

        <CollectionsSection
          collections={collections}
          activeCollectionId={activeCollectionId}
          onSelectCollection={setActiveCollectionId}
          onDeleteCollection={deleteCollection}
          onCreateClick={() => setIsDialogOpen(true)}
          onOpenAddFiles={(col) => setTargetCollectionForAdd(col)}
          onShareToChat={(filenames) => onAddToChat?.(filenames.slice(0, MAX_CHAT_FILES))}
        />

        <FilesFilterBar
          categoryFilter={categoryFilter}
          onCategoryChange={setCategoryFilter}
          counts={counts}
          sortAsc={sortAsc}
          onToggleSort={() => setSortAsc((v) => !v)}
          viewMode={viewMode}
          onViewModeChange={setViewMode}
        />

        {/* Files Grid / List */}
        {isLoading ? (
          <FilesSkeleton viewMode={viewMode} />
        ) : filteredFiles.length === 0 ? (
          <div className="w-full py-16 flex flex-col items-center justify-center text-center space-y-3 border border-dashed border-white/[0.08] rounded-3xl bg-white/[0.01]">
            <div className="w-12 h-12 rounded-2xl bg-white/[0.04] flex items-center justify-center text-neutral-400">
              <FileText size={22} />
            </div>
            <p className="text-sm font-semibold text-neutral-200">No files found</p>
            <p className="text-xs text-neutral-400 max-w-sm">
              Upload project documentation, brand guidelines, images, or mockups to ground your AI prototypes.
            </p>
            <Button
              size="sm"
              onClick={() => fileInputRef.current?.click()}
              className="mt-2 h-8 px-4 bg-blue-600 hover:bg-blue-500 text-white rounded-full text-xs font-medium"
            >
              Upload file
            </Button>
          </div>
        ) : viewMode === 'list' ? (
          <div className="border border-white/[0.08] rounded-2xl overflow-hidden divide-y divide-white/[0.06] bg-[#1a1c20]">
            {filteredFiles.map((file) => (
              <FileRow
                key={file.name}
                file={file}
                isSelected={selectedFilenames.has(file.name)}
                onToggleSelect={toggleSelectFile}
              />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(170px,1fr))] gap-4">
            {filteredFiles.map((file) => (
              <FileCard
                key={file.name}
                file={file}
                isSelected={selectedFilenames.has(file.name)}
                onToggleSelect={toggleSelectFile}
              />
            ))}
          </div>
        )}
      </div>

      {/* Floating Action Bar */}
      <FilesFloatingBar
        selectedCount={selectedFilenames.size}
        collections={collections}
        onAddToChat={() => {
          onAddToChat?.(Array.from(selectedFilenames).slice(0, MAX_CHAT_FILES));
          clearSelection();
        }}
        onAddToCollection={addSelectedToCollection}
        onCreateCollectionAndAdd={() => setIsDialogOpen(true)}
        onDeleteSelected={deleteSelectedFiles}
        onClearSelection={clearSelection}
      />

      {/* Collection Creation Dialog */}
      <CreateCollectionDialog
        open={isDialogOpen}
        onOpenChange={setIsDialogOpen}
        onCreate={async (name) => {
          await createCollection(name);
        }}
      />

      {/* Add Files To Collection Dialog */}
      <AddFilesToCollectionDialog
        open={!!targetCollectionForAdd}
        onOpenChange={(open) => !open && setTargetCollectionForAdd(null)}
        collection={targetCollectionForAdd}
        allFiles={files}
        onAddFiles={async (colId, filenames) => {
          await addFilesToCollection(colId, filenames);
        }}
        onUploadAndAdd={async (filesToUpload, colId) => {
          return await uploadFiles(filesToUpload, colId);
        }}
      />
    </div>
  );
}

export default FilesTab;
