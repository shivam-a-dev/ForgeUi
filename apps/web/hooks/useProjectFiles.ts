import * as React from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { ProjectFileDetail, ProjectCollection } from '@/lib/types';
import {
  getProjectFilesDetailed,
  deleteProjectFile,
  getProjectCollections,
  createProjectCollection,
  deleteProjectCollection,
  addFilesToCollection,
  removeFileFromCollection,
  getUploadUrl,
  triggerIngestion,
} from '@/lib/api';

export type FileCategoryFilter = 'all' | 'image' | 'video' | 'document';
export type FileViewMode = 'cards' | 'grid' | 'list';

export const projectFilesKeys = {
  all: (projectId: string) => ['project-files', projectId] as const,
  collections: (projectId: string) => ['project-collections', projectId] as const,
};

export function useProjectFiles(projectId: string) {
  const queryClient = useQueryClient();

  // Filters & layout state
  const [searchQuery, setSearchQuery] = React.useState('');
  const [categoryFilter, setCategoryFilter] = React.useState<FileCategoryFilter>('all');
  const [activeCollectionId, setActiveCollectionId] = React.useState<string | null>(null);
  const [viewMode, setViewMode] = React.useState<FileViewMode>('cards');
  const [sortAsc, setSortAsc] = React.useState(false);

  // Selection
  const [selectedFilenames, setSelectedFilenames] = React.useState<Set<string>>(new Set());

  // TanStack Queries for files & collections
  const filesQuery = useQuery({
    queryKey: projectFilesKeys.all(projectId),
    queryFn: async () => {
      const res = await getProjectFilesDetailed(projectId);
      return (res.file_details || []).filter(
        (f) => f.name && !['assets', 'screenshots', 'generated', 'ForgeUIPrototype.tsx'].includes(f.name)
      );
    },
    enabled: Boolean(projectId),
  });

  const collectionsQuery = useQuery({
    queryKey: projectFilesKeys.collections(projectId),
    queryFn: async () => {
      const res = await getProjectCollections(projectId);
      return res || [];
    },
    enabled: Boolean(projectId),
  });

  const files = filesQuery.data ?? [];
  const collections = collectionsQuery.data ?? [];

  // Mutations
  const uploadMutation = useMutation({
    mutationFn: async ({
      fileList,
      targetCollectionId,
    }: {
      fileList: FileList | File[];
      targetCollectionId?: string;
    }) => {
      if (!fileList || fileList.length === 0 || !projectId) return [];
      const uploadedNames: string[] = [];
      for (const file of Array.from(fileList)) {
        const { signed_url } = await getUploadUrl(projectId, file.name);
        const upRes = await fetch(signed_url, {
          method: 'PUT',
          body: file,
          headers: { 'Content-Type': file.type || 'application/octet-stream' },
        });
        if (!upRes.ok) throw new Error(`Upload failed for ${file.name}`);
        await triggerIngestion(projectId, file.name);
        uploadedNames.push(file.name);
      }
      if (targetCollectionId && uploadedNames.length > 0) {
        await addFilesToCollection(projectId, targetCollectionId, uploadedNames);
      }
      return uploadedNames;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.all(projectId) });
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.collections(projectId) });
    },
  });

  const deleteFilesMutation = useMutation({
    mutationFn: async (names: string[]) => {
      await Promise.all(names.map((name) => deleteProjectFile(projectId, name)));
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.all(projectId) });
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.collections(projectId) });
    },
  });

  const createCollectionMutation = useMutation({
    mutationFn: async (name: string) => {
      const trimmed = name.trim();
      if (!trimmed || !projectId) return null;
      return await createProjectCollection(projectId, trimmed);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.collections(projectId) });
    },
  });

  const deleteCollectionMutation = useMutation({
    mutationFn: (collectionId: string) => deleteProjectCollection(projectId, collectionId),
    onSuccess: (_, collectionId) => {
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.collections(projectId) });
      if (activeCollectionId === collectionId) {
        setActiveCollectionId(null);
      }
    },
  });

  const addFilesToCollectionMutation = useMutation({
    mutationFn: ({ collectionId, filenames }: { collectionId: string; filenames: string[] }) =>
      addFilesToCollection(projectId, collectionId, filenames),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.all(projectId) });
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.collections(projectId) });
    },
  });

  const removeFileFromCollectionMutation = useMutation({
    mutationFn: ({ collectionId, filename }: { collectionId: string; filename: string }) =>
      removeFileFromCollection(projectId, collectionId, filename),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.all(projectId) });
      queryClient.invalidateQueries({ queryKey: projectFilesKeys.collections(projectId) });
    },
  });

  // Action callbacks
  const refresh = React.useCallback(async () => {
    await Promise.all([filesQuery.refetch(), collectionsQuery.refetch()]);
  }, [filesQuery, collectionsQuery]);

  const uploadFiles = React.useCallback(
    async (fileList: FileList | File[], targetCollectionId?: string) => {
      return await uploadMutation.mutateAsync({ fileList, targetCollectionId });
    },
    [uploadMutation]
  );

  const deleteSelectedFiles = React.useCallback(async () => {
    if (selectedFilenames.size === 0 || !projectId) return;
    const names = Array.from(selectedFilenames);
    await deleteFilesMutation.mutateAsync(names);
    setSelectedFilenames(new Set());
  }, [projectId, selectedFilenames, deleteFilesMutation]);

  const handleCreateCollection = React.useCallback(
    async (name: string) => {
      return await createCollectionMutation.mutateAsync(name);
    },
    [createCollectionMutation]
  );

  const handleDeleteCollection = React.useCallback(
    async (collectionId: string) => {
      await deleteCollectionMutation.mutateAsync(collectionId);
    },
    [deleteCollectionMutation]
  );

  const handleAddSelectedToCollection = React.useCallback(
    async (collectionId: string) => {
      if (selectedFilenames.size === 0 || !projectId) return;
      await addFilesToCollectionMutation.mutateAsync({
        collectionId,
        filenames: Array.from(selectedFilenames),
      });
    },
    [projectId, selectedFilenames, addFilesToCollectionMutation]
  );

  const handleAddFilesToCollection = React.useCallback(
    async (collectionId: string, filenames: string[]) => {
      if (!projectId || !collectionId || filenames.length === 0) return;
      await addFilesToCollectionMutation.mutateAsync({ collectionId, filenames });
    },
    [projectId, addFilesToCollectionMutation]
  );

  const handleRemoveFromCollection = React.useCallback(
    async (collectionId: string, filename: string) => {
      if (!projectId) return;
      await removeFileFromCollectionMutation.mutateAsync({ collectionId, filename });
    },
    [projectId, removeFileFromCollectionMutation]
  );

  // Selection helpers
  const toggleSelectFile = React.useCallback((filename: string) => {
    setSelectedFilenames((prev) => {
      const next = new Set(prev);
      if (next.has(filename)) next.delete(filename);
      else next.add(filename);
      return next;
    });
  }, []);

  const selectAll = React.useCallback(() => {
    setSelectedFilenames(new Set(files.map((f) => f.name)));
  }, [files]);

  const clearSelection = React.useCallback(() => {
    setSelectedFilenames(new Set());
  }, []);

  // Filtered files memo
  const filteredFiles = React.useMemo(() => {
    return files
      .filter((file) => {
        if (categoryFilter !== 'all' && file.category !== categoryFilter) return false;
        if (activeCollectionId && (!file.collection_ids || !file.collection_ids.includes(activeCollectionId))) {
          return false;
        }
        if (searchQuery.trim()) {
          const q = searchQuery.toLowerCase();
          return file.name.toLowerCase().includes(q) || file.extension.toLowerCase().includes(q);
        }
        return true;
      })
      .sort((a, b) => {
        const tA = new Date(a.created_at || 0).getTime();
        const tB = new Date(b.created_at || 0).getTime();
        return sortAsc ? tA - tB : tB - tA;
      });
  }, [files, categoryFilter, activeCollectionId, searchQuery, sortAsc]);

  // Counts memo
  const counts = React.useMemo(() => {
    let images = 0;
    let videos = 0;
    let docs = 0;
    for (const f of files) {
      if (f.category === 'image') images++;
      else if (f.category === 'video') videos++;
      else docs++;
    }
    return {
      all: files.length,
      image: images,
      video: videos,
      document: docs,
    };
  }, [files]);

  return {
    files,
    filteredFiles,
    collections,
    counts,
    isLoading: filesQuery.isLoading || collectionsQuery.isLoading,
    isUploading: uploadMutation.isPending,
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
    selectAll,
    clearSelection,
    uploadFiles,
    deleteSelectedFiles,
    createCollection: handleCreateCollection,
    deleteCollection: handleDeleteCollection,
    addSelectedToCollection: handleAddSelectedToCollection,
    addFilesToCollection: handleAddFilesToCollection,
    removeFromCollection: handleRemoveFromCollection,
    refresh,
  };
}
