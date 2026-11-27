// hooks/useImagePaste.ts
'use client';

import { useState, useCallback, useRef, useEffect } from 'react';
import { useMutation } from '@tanstack/react-query';
import { getUploadUrl, triggerIngestion } from '@/lib/api';

export interface UseImagePasteOptions {
  projectId: string;
  currentCount?: number;
  maxImages?: number;
  onSuccess?: (filename: string, file: File) => void;
  onError?: (error: Error) => void;
}

export interface UseImagePasteReturn {
  isUploadingImage: boolean;
  previewUrls: Record<string, string>;
  handlePaste: (e: React.ClipboardEvent) => Promise<void>;
  uploadPastedImage: (file: File) => Promise<string | null>;
}

export function isImageFile(filename: string): boolean {
  return /\.(png|jpe?g|gif|webp|svg|bmp|ico)$/i.test(filename);
}

export function useImagePaste({
  projectId,
  currentCount = 0,
  maxImages = 5,
  onSuccess,
  onError,
}: UseImagePasteOptions): UseImagePasteReturn {
  const [previewUrls, setPreviewUrls] = useState<Record<string, string>>({});
  const activeObjectUrls = useRef<string[]>([]);

  // Revoke object URLs on unmount to avoid memory leaks
  useEffect(() => {
    return () => {
      activeObjectUrls.current.forEach((url) => {
        try {
          URL.revokeObjectURL(url);
        } catch {
          // ignore cleanup errors
        }
      });
      activeObjectUrls.current = [];
    };
  }, []);

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      if (!projectId) {
        throw new Error('No projectId provided for image upload');
      }

      // Generate clean timestamped filename to prevent naming collisions
      const rawExt = file.name.split('.').pop() || file.type.split('/')[1] || 'png';
      const cleanExt = rawExt.replace(/[^a-zA-Z0-9]/g, '').toLowerCase() || 'png';
      const baseName = file.name
        ? file.name.replace(/\.[^/.]+$/, '').replace(/[^a-zA-Z0-9_-]/g, '_')
        : 'pasted_image';
      
      const timestamp = new Date().toISOString().replace(/[-:T.]/g, '').slice(0, 14);
      const filename =
        !baseName || baseName === 'image' || baseName === 'blob'
          ? `pasted_image_${timestamp}.${cleanExt}`
          : `${baseName}_${timestamp}.${cleanExt}`;

      // Create local object URL for instant UI preview thumbnail
      const objectUrl = URL.createObjectURL(file);
      activeObjectUrls.current.push(objectUrl);
      setPreviewUrls((prev) => ({ ...prev, [filename]: objectUrl }));

      // 1. Request Signed Upload URL from FastAPI
      const { signed_url } = await getUploadUrl(projectId, filename);

      // 2. Upload file directly to Supabase Storage
      const uploadRes = await fetch(signed_url, {
        method: 'PUT',
        body: file,
        headers: {
          'Content-Type': file.type || 'image/png',
        },
      });

      if (!uploadRes.ok) {
        throw new Error(`Failed to upload image to storage (Status ${uploadRes.status})`);
      }

      // 3. Trigger ingestion (backend safely acknowledges image storage)
      try {
        await triggerIngestion(projectId, filename);
      } catch (ingestErr) {
        console.warn('[useImagePaste] Ingestion notice for image:', ingestErr);
      }

      return { filename, file };
    },
    onSuccess: ({ filename, file }) => {
      onSuccess?.(filename, file);
    },
    onError: (err: unknown) => {
      console.error('[useImagePaste] Failed to upload pasted image:', err);
      const error = err instanceof Error ? err : new Error(String(err));
      onError?.(error);
    },
  });

  const uploadPastedImage = useCallback(
    async (file: File): Promise<string | null> => {
      if (!projectId) {
        console.warn('[useImagePaste] No projectId provided for image upload');
        return null;
      }

      if (currentCount >= maxImages) {
        const error = new Error(`Maximum ${maxImages} images are allowed.`);
        onError?.(error);
        return null;
      }

      try {
        const res = await uploadMutation.mutateAsync(file);
        return res.filename;
      } catch {
        return null;
      }
    },
    [projectId, currentCount, maxImages, onError, uploadMutation]
  );

  const lastPasteTimestampRef = useRef<number>(0);

  const handlePaste = useCallback(
    async (e: React.ClipboardEvent) => {
      // Prevent rapid double-fire or bubbling from parent containers
      const now = Date.now();
      if (now - lastPasteTimestampRef.current < 400) {
        e.preventDefault();
        e.stopPropagation();
        return;
      }

      // 1. Inspect clipboardData items
      const items = e.clipboardData?.items;
      let targetFile: File | null = null;

      if (items && items.length > 0) {
        for (let i = 0; i < items.length; i++) {
          const item = items[i];
          if (item.type.startsWith('image/')) {
            const file = item.getAsFile();
            if (file) {
              targetFile = file;
              break;
            }
          }
        }
      }

      // 2. Fallback check on clipboardData.files
      if (!targetFile && e.clipboardData?.files?.length) {
        const files = Array.from(e.clipboardData.files);
        const img = files.find((f) => f.type.startsWith('image/'));
        if (img) targetFile = img;
      }

      // If no image was pasted, do NOT preventDefault to allow standard text paste into textarea
      if (!targetFile) {
        return;
      }

      // Prevent default text paste and stop bubbling
      e.preventDefault();
      e.stopPropagation();

      if (currentCount >= maxImages) {
        onError?.(new Error(`Maximum ${maxImages} images are allowed.`));
        return;
      }

      lastPasteTimestampRef.current = now;

      await uploadPastedImage(targetFile);
    },
    [uploadPastedImage, currentCount, maxImages, onError]
  );

  return {
    isUploadingImage: uploadMutation.isPending,
    previewUrls,
    handlePaste,
    uploadPastedImage,
  };
}
