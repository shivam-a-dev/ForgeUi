'use client';

import * as React from 'react';
import { UploadCloud, ArrowUpDown, FileText, Image as ImageIcon, Film } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CommonDialog } from '@/components/ui/common-dialog';
import { SearchInput } from '@/components/ui/search-input';
import { Checkbox } from '@/components/ui/checkbox';
import { ScrollArea } from '@/components/ui/scroll-area';
import { ProjectCollection, ProjectFileDetail } from '@/lib/types';
import { cn } from 'cn';

interface AddFilesToCollectionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  collection: ProjectCollection | null;
  allFiles: ProjectFileDetail[];
  onAddFiles: (collectionId: string, filenames: string[]) => Promise<void>;
  onUploadAndAdd: (files: FileList | File[], collectionId: string) => Promise<any>;
}

export function AddFilesToCollectionDialog({
  open,
  onOpenChange,
  collection,
  allFiles,
  onAddFiles,
  onUploadAndAdd,
}: AddFilesToCollectionDialogProps) {
  const [search, setSearch] = React.useState('');
  const [sortAsc, setSortAsc] = React.useState(false);
  const [selectedNames, setSelectedNames] = React.useState<Set<string>>(new Set());
  const [isSubmitting, setIsSubmitting] = React.useState(false);
  const [isUploading, setIsUploading] = React.useState(false);
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  // Sync initial selected files when dialog opens
  React.useEffect(() => {
    if (open && collection) {
      setSelectedNames(new Set(collection.filenames || []));
      setSearch('');
    }
  }, [open, collection]);

  if (!collection) return null;

  const filteredFiles = allFiles
    .filter((file) => {
      if (!search.trim()) return true;
      const q = search.toLowerCase();
      return file.name.toLowerCase().includes(q) || file.extension.toLowerCase().includes(q);
    })
    .sort((a, b) => {
      const tA = new Date(a.created_at || 0).getTime();
      const tB = new Date(b.created_at || 0).getTime();
      return sortAsc ? tA - tB : tB - tA;
    });

  const isAllSelected =
    filteredFiles.length > 0 && filteredFiles.every((f) => selectedNames.has(f.name));

  const toggleSelectAll = () => {
    setSelectedNames((prev) => {
      const next = new Set(prev);
      if (isAllSelected) {
        filteredFiles.forEach((f) => next.delete(f.name));
      } else {
        filteredFiles.forEach((f) => next.add(f.name));
      }
      return next;
    });
  };

  const toggleFile = (name: string) => {
    setSelectedNames((prev) => {
      const next = new Set(prev);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  };

  const handleUploadChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files?.length) return;
    setIsUploading(true);
    try {
      const uploadedNames = await onUploadAndAdd(e.target.files, collection.id);
      if (uploadedNames && Array.isArray(uploadedNames)) {
        setSelectedNames((prev) => new Set([...prev, ...uploadedNames]));
      }
    } catch (err) {
      console.error('[AddFilesToCollectionDialog] Upload error:', err);
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleSubmit = async () => {
    if (!collection) return;
    setIsSubmitting(true);
    try {
      await onAddFiles(collection.id, Array.from(selectedNames));
      onOpenChange(false);
    } catch (err) {
      console.error('[AddFilesToCollectionDialog] Submit error:', err);
    } finally {
      setIsSubmitting(false);
    }
  };

  const formatFileSize = (bytes?: number) => {
    if (!bytes) return '—';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} kB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const formatDate = (dateStr?: string) => {
    if (!dateStr) return '—';
    const date = new Date(dateStr);
    const now = new Date();
    const isToday =
      date.getDate() === now.getDate() &&
      date.getMonth() === now.getMonth() &&
      date.getFullYear() === now.getFullYear();
    return isToday ? 'Today' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  };

  return (
    <>
      {/* Hidden file input for direct upload */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={handleUploadChange}
      />

      <CommonDialog
        open={open}
        onOpenChange={onOpenChange}
        title="Add files to collection"
        maxWidth="lg"
        headerActions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isUploading}
            onClick={() => fileInputRef.current?.click()}
            className="h-8 px-3.5 border-blue-500 text-blue-400 hover:text-white hover:bg-blue-600/20 bg-blue-600/10 rounded-full text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <UploadCloud size={14} className={cn('text-blue-400', isUploading && 'animate-spin')} />
            <span>{isUploading ? 'Uploading...' : 'Upload files'}</span>
          </Button>
        }
        footer={
          <>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => onOpenChange(false)}
              className="text-xs"
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="default"
              size="sm"
              onClick={handleSubmit}
              disabled={isSubmitting || selectedNames.size === 0}
              className="rounded-xl text-xs font-medium px-4 h-8"
            >
              {isSubmitting ? 'Saving...' : 'Add files'}
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          {/* Search using shared SearchInput & Sort Controls */}
          <div className="flex items-center gap-2">
            <SearchInput
              placeholder="Search files"
              value={search}
              onChange={setSearch}
              suggestions={allFiles.map((f) => f.name)}
              className="h-8.5 rounded-xl bg-[#141517]"
            />
            <Button
              type="button"
              variant="ghost"
              size="xs"
              onClick={() => setSortAsc((v) => !v)}
              className="h-8.5 w-8.5 p-0 rounded-xl text-neutral-400 hover:text-white hover:bg-white/[0.06] cursor-pointer shrink-0"
              title={sortAsc ? 'Oldest first' : 'Newest first'}
            >
              <ArrowUpDown size={14} />
            </Button>
          </div>

          {/* Files Table List */}
          <div className="border border-white/[0.08] rounded-2xl overflow-hidden bg-[#141517]">
            {/* Table Header with Checkbox */}
            <div className="grid grid-cols-[36px_1fr_90px_70px] items-center px-3 py-2 text-[11px] font-semibold text-neutral-400 border-b border-white/[0.06] select-none bg-white/[0.02]">
              <div className="flex items-center justify-center">
                <Checkbox
                  checked={isAllSelected}
                  onCheckedChange={toggleSelectAll}
                />
              </div>
              <div>Name</div>
              <div>Updated</div>
              <div className="text-right pr-2">Size</div>
            </div>

            {/* Table Rows */}
            <ScrollArea className="max-h-64 overflow-y-auto divide-y divide-white/[0.04]">
              {filteredFiles.length === 0 ? (
                <div className="py-12 text-center text-xs text-neutral-400">
                  <FileText size={24} className="mx-auto mb-2 text-neutral-500" />
                  <p>No project files found</p>
                  <Button
                    size="xs"
                    variant="ghost"
                    onClick={() => fileInputRef.current?.click()}
                    className="mt-2 text-xs text-blue-400 hover:text-blue-300"
                  >
                    Upload a file
                  </Button>
                </div>
              ) : (
                filteredFiles.map((file) => {
                  const isChecked = selectedNames.has(file.name);
                  return (
                    <div
                      key={file.name}
                      onClick={() => toggleFile(file.name)}
                      className={cn(
                        'grid grid-cols-[36px_1fr_90px_70px] items-center px-3 py-2.5 text-xs text-neutral-300 hover:bg-white/[0.04] cursor-pointer transition-colors select-none',
                        isChecked && 'bg-blue-600/10'
                      )}
                    >
                      {/* Checkbox */}
                      <div
                        className="flex items-center justify-center"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <Checkbox
                          checked={isChecked}
                          onCheckedChange={() => toggleFile(file.name)}
                        />
                      </div>

                      {/* File Name & Preview Thumbnail */}
                      <div className="flex items-center gap-2.5 min-w-0 pr-2">
                        <div className="w-7 h-7 rounded-lg bg-[#24272c] overflow-hidden flex items-center justify-center shrink-0 border border-white/[0.08]">
                          {file.category === 'image' && file.url ? (
                            <img src={file.url} alt="" className="w-full h-full object-cover" />
                          ) : file.category === 'video' ? (
                            <Film size={12} className="text-purple-400" />
                          ) : (
                            <FileText size={12} className="text-blue-400" />
                          )}
                        </div>
                        <span className="truncate font-medium text-neutral-200" title={file.name}>
                          {file.name}
                        </span>
                      </div>

                      {/* Updated */}
                      <div className="text-neutral-400 font-mono text-[11px]">
                        {formatDate(file.created_at)}
                      </div>

                      {/* Size */}
                      <div className="text-neutral-400 font-mono text-[11px] text-right pr-2">
                        {formatFileSize(file.size)}
                      </div>
                    </div>
                  );
                })
              )}
            </ScrollArea>
          </div>
        </div>
      </CommonDialog>
    </>
  );
}

export default AddFilesToCollectionDialog;
