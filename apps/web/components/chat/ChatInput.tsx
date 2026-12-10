// components/chat/ChatInput.tsx
'use client';

import { useState, useRef, useEffect, useMemo } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Paperclip, Mic, ArrowUp, Square, ChevronDown, Loader2, Lock, Sparkles, Link2, ExternalLink, FileText } from 'lucide-react';
import { getUploadUrl, triggerIngestion } from '@/lib/api';
import { useAuthProfile } from '@/hooks/useAuthProfile';
import { useModelTierStore } from '@/store/modelTierStore';
import { useImagePaste } from '@/hooks/useImagePaste';
import { useVoiceRecorder } from '@/hooks/useVoiceRecorder';
import { useTypewriterPlaceholder } from '@/hooks/useTypewriterPlaceholder';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { CommonDropdown } from '@/components/ui/common-dropdown';
import { CommonDialog } from '@/components/ui/common-dialog';
import { ImagePreviewModal } from '@/components/ui/image-preview-modal';
import { ChatIconButton } from '@/components/chat/ChatIconButton';
import { ChatAttachments, type TextAttachmentMeta } from '@/components/chat/ChatAttachments';
import { ModelTierSelector } from '@/components/chat/ModelTierSelector';
import { splitTextWithUrls, extractUniqueUrls } from '@/components/chat/LinkifiedText';
import { cn } from 'cn';

const LARGE_PASTE_CHAR_THRESHOLD = 1200;
const LARGE_PASTE_LINE_THRESHOLD = 20;

interface ChatInputProps {
  projectId: string;
  onSend: (prompt: string, attachedFiles: string[], mode: "plan" | "build") => void;
  onStop?: () => void;
  isGenerating?: boolean;
  disabled: boolean;
  onFilesUploaded?: (filename: string) => void;
  mode?: "plan" | "build";
  onModeChange?: (mode: "plan" | "build") => void;
  attachedFiles?: string[];
  onAttachedFilesChange?: (files: string[]) => void;
  className?: string;
  formClassName?: string;
}

export default function ChatInput({ 
  projectId, 
  onSend, 
  onStop,
  isGenerating = false,
  disabled, 
  onFilesUploaded,
  mode: propMode,
  onModeChange,
  attachedFiles: propAttachedFiles,
  onAttachedFilesChange,
  className,
  formClassName,
}: ChatInputProps) {
  const [prompt, setPrompt] = useState('');
  const [internalMode, setInternalMode] = useState<"plan" | "build">("plan");
  const mode = propMode !== undefined ? propMode : internalMode;

  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [internalAttachedFiles, setInternalAttachedFiles] = useState<string[]>([]);
  const attachedFiles = propAttachedFiles !== undefined ? propAttachedFiles : internalAttachedFiles;

  const setAttachedFiles = (updater: string[] | ((prev: string[]) => string[])) => {
    const next = typeof updater === 'function' ? updater(attachedFiles) : updater;
    setInternalAttachedFiles(next);
    onAttachedFilesChange?.(next);
  };

  const [enlargedImage, setEnlargedImage] = useState<string | null>(null);
  const [textPreviews, setTextPreviews] = useState<Record<string, TextAttachmentMeta>>({});
  const [previewTextFile, setPreviewTextFile] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const backdropRef = useRef<HTMLDivElement>(null);
  const { quotaExhausted, buildLimit, accessRequestStatus } = useAuthProfile();
  const setRequestModalOpen = useModelTierStore((s) => s.setRequestModalOpen);

  const promptSegments = useMemo(() => splitTextWithUrls(prompt), [prompt]);
  const detectedUrls = useMemo(() => extractUniqueUrls(prompt), [prompt]);
  const hasPromptUrls = detectedUrls.length > 0;

  const uploadFileMutation = useMutation({
    mutationFn: async (file: File) => {
      const { signed_url } = await getUploadUrl(projectId, file.name);
      const uploadRes = await fetch(signed_url, {
        method: 'PUT',
        body: file,
        headers: { 'Content-Type': file.type || 'application/octet-stream' },
      });
      if (!uploadRes.ok) throw new Error('Failed to upload file to storage');

      await triggerIngestion(projectId, file.name);
      return file.name;
    },
    onSuccess: (filename) => {
      setAttachedFiles((prev) => (prev.includes(filename) ? prev : [...prev, filename]));
      onFilesUploaded?.(filename);
    },
    onError: (error: unknown) => {
      console.error('[ChatInput] Upload error:', error);
      alert('Failed to upload document for ingestion.');
    },
    onSettled: () => {
      if (fileInputRef.current) fileInputRef.current.value = '';
    },
  });

  const isUploading = uploadFileMutation.isPending;

  const placeholderText = useTypewriterPlaceholder(mode);

  // Hook for image pasting from clipboard
  const { isUploadingImage, previewUrls, handlePaste } = useImagePaste({
    projectId,
    currentCount: attachedFiles.length,
    maxImages: 5,
    onSuccess: (filename) => {
      setAttachedFiles((prev) => (prev.includes(filename) ? prev : [...prev, filename]));
      onFilesUploaded?.(filename);
    },
    onError: (err) => alert(err.message || 'Failed to upload pasted image.'),
  });

  // Hook for Whisper voice recording
  const { isRecording, isTranscribing, recordingSeconds, toggleRecording } = useVoiceRecorder({
    onTranscribeSuccess: (text) => {
      setPrompt((prev) => {
        const cleaned = text.trim();
        const updated = prev.trim() ? `${prev.trim()} ${cleaned}` : cleaned;
        setTimeout(() => {
          if (textareaRef.current) {
            textareaRef.current.style.height = 'auto';
            textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
            textareaRef.current.focus();
          }
        }, 50);
        return updated;
      });
    },
    onError: (err) => alert(err.message || 'Voice recording failed.'),
  });

  // Keyboard shortcut: Option+P / Alt+P to switch mode; Escape to stop
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && (e.key === 'p' || e.key === 'P' || e.code === 'KeyP' || e.key === 'π')) {
        e.preventDefault();
        const next = mode === 'plan' ? 'build' : 'plan';
        setInternalMode(next);
        onModeChange?.(next);
      }
      if (e.key === 'Escape' && isGenerating && onStop) {
        e.preventDefault();
        onStop();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [mode, onModeChange, isGenerating, onStop]);

  const syncBackdropScroll = () => {
    if (backdropRef.current && textareaRef.current) {
      backdropRef.current.scrollTop = textareaRef.current.scrollTop;
      backdropRef.current.scrollLeft = textareaRef.current.scrollLeft;
    }
  };

  useEffect(() => {
    syncBackdropScroll();
  }, [prompt]);

  const handleTextareaChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setPrompt(e.target.value);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
    }
    requestAnimationFrame(syncBackdropScroll);
  };

  const handleComposerPaste = async (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    const hasClipboardImage =
      Boolean(items && Array.from(items).some((item) => item.type.startsWith('image/'))) ||
      Boolean(e.clipboardData?.files && Array.from(e.clipboardData.files).some((f) => f.type.startsWith('image/')));

    if (hasClipboardImage) {
      await handlePaste(e);
      return;
    }

    const pastedText = e.clipboardData?.getData('text/plain') || '';
    if (!pastedText) return;

    const lineCount = pastedText.split(/\r?\n/).length;
    const isTooLarge =
      pastedText.length >= LARGE_PASTE_CHAR_THRESHOLD ||
      lineCount >= LARGE_PASTE_LINE_THRESHOLD ||
      (prompt.length + pastedText.length > 2000 && pastedText.length >= 600);

    if (isTooLarge && projectId) {
      e.preventDefault();
      e.stopPropagation();

      const timestamp = new Date().toISOString().replace(/[-:T.]/g, '').slice(0, 14);
      const filename = `pasted-text-${timestamp}.txt`;
      const txtFile = new File([pastedText], filename, { type: 'text/plain;charset=utf-8' });

      setTextPreviews((prev) => ({
        ...prev,
        [filename]: {
          content: pastedText,
          chars: pastedText.length,
          lines: lineCount,
        },
      }));
      uploadFileMutation.mutate(txtFile);
    }
  };

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (quotaExhausted) {
      setRequestModalOpen(true);
      return;
    }
    const trimmed = prompt.trim();
    const hasAttachments = attachedFiles.length > 0;
    if ((!trimmed && !hasAttachments) || disabled || isUploading || isUploadingImage) return;

    const finalPrompt = trimmed || 'Build based on the attached file(s).';
    onSend(finalPrompt, [...attachedFiles], mode);
    setPrompt('');
    setAttachedFiles([]);
    setTextPreviews({});
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.name.toLowerCase().endsWith('.txt') || file.type === 'text/plain') {
      file.text().then((content) => {
        setTextPreviews((prev) => ({
          ...prev,
          [file.name]: {
            content,
            chars: content.length,
            lines: content.split(/\r?\n/).length,
          },
        }));
      }).catch(() => {});
    }
    uploadFileMutation.mutate(file);
  };

  const canSend = Boolean(prompt.trim() || attachedFiles.length > 0);
  const isSendDisabled = disabled || isUploading || isUploadingImage || !canSend;

  return (
    <div className={cn("relative p-4 shrink-0", className)}>
      {quotaExhausted && !isGenerating && (
        <button
          type="button"
          onClick={() => setRequestModalOpen(true)}
          className="mb-2.5 w-full flex items-center justify-between gap-3 rounded-xl border border-amber-400/30 bg-amber-500/10 hover:bg-amber-500/15 px-3.5 py-2 text-left transition-colors cursor-pointer"
        >
          <div className="flex items-center gap-2 min-w-0">
            <Lock className="size-3.5 text-amber-300 shrink-0" />
            <span className="text-xs text-amber-100 truncate">
              You&apos;ve used all {buildLimit} Public Beta builds — unlock unlimited builds with Pro access.
            </span>
          </div>
          <span className="inline-flex items-center gap-1 rounded-lg bg-amber-400/20 border border-amber-300/30 px-2 py-0.5 text-[11px] font-medium text-amber-200 shrink-0">
            <Sparkles className="size-3" />
            {accessRequestStatus === 'pending' ? 'Requested' : 'Request Access'}
          </span>
        </button>
      )}
      <form
        onSubmit={handleSubmit}
        className={cn(
          "relative flex flex-col w-full bg-gradient-to-b from-[#080B11] to-[#05070B] hover:border-white/15 focus-within:border-cyan-500/35 focus-within:ring-1 focus-within:ring-cyan-500/20 border border-white/[0.08] rounded-2xl p-3.5 shadow-[inset_0_3px_8px_rgba(0,0,0,0.85),inset_0_1px_2px_rgba(0,0,0,0.9),inset_0_-1px_0_rgba(255,255,255,0.05),0_4px_16px_rgba(0,0,0,0.4)] transition-all",
          formClassName
        )}
      >
        <Input 
          type="file" 
          ref={fileInputRef} 
          onChange={handleFileChange} 
          className="hidden" 
          accept=".pdf,.txt,.md,.json,.png,.jpg,.jpeg,.webp"
        />

        {/* Attached files, auto-.txt pastes, and pasted images */}
        <ChatAttachments
          files={attachedFiles}
          previewUrls={previewUrls}
          textPreviews={textPreviews}
          isUploadingImage={isUploadingImage}
          isUploadingDoc={isUploading}
          onRemove={(name) => {
            setAttachedFiles((prev) => prev.filter((f) => f !== name));
            setTextPreviews((prev) => {
              if (!(name in prev)) return prev;
              const next = { ...prev };
              delete next[name];
              return next;
            });
          }}
          onEnlargeImage={setEnlargedImage}
          onPreviewText={(name) => setPreviewTextFile(name)}
        />

        {/* Textarea with synchronized inline link-highlighting backdrop */}
        <div className="relative w-full">
          {hasPromptUrls && (
            <div
              ref={backdropRef}
              aria-hidden="true"
              className="pointer-events-none select-none absolute inset-0 overflow-hidden box-border font-sans px-0 py-1 text-sm leading-relaxed whitespace-pre-wrap break-words text-neutral-100"
            >
              {promptSegments.map((seg, idx) =>
                seg.type === 'url' ? (
                  <span
                    key={idx}
                    className="text-cyan-300 underline decoration-cyan-400/85 underline-offset-2 bg-cyan-500/15 rounded-[3px]"
                  >
                    {seg.value}
                  </span>
                ) : (
                  <span key={idx}>{seg.value}</span>
                )
              )}
              {prompt.endsWith('\n') ? '\n ' : null}
            </div>
          )}

          <Textarea
            ref={textareaRef}
            value={prompt}
            onChange={handleTextareaChange}
            onScroll={syncBackdropScroll}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSubmit(e);
              }
            }}
            onPaste={handleComposerPaste}
            placeholder={placeholderText}
            disabled={disabled || isUploading || isUploadingImage}
            rows={1}
            className={cn(
              "relative z-10 w-full box-border font-sans bg-transparent border-0 ring-0 focus-visible:ring-0 focus-visible:border-0 shadow-none rounded-none px-0 py-1 text-sm md:text-sm placeholder:text-neutral-500 resize-none min-h-[38px] max-h-[160px] leading-relaxed",
              hasPromptUrls
                ? "text-transparent caret-white selection:bg-cyan-500/35"
                : "text-neutral-100"
            )}
          />
        </div>

        {/* Clickable link badges for detected URLs in composer */}
        {detectedUrls.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
            {detectedUrls.slice(0, 3).map((link) => (
              <a
                key={link.href}
                href={link.href}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-400/25 hover:border-cyan-400/45 px-2.5 py-0.5 text-[11px] font-medium text-cyan-300 transition-colors max-w-[260px]"
                title={link.href}
              >
                <Link2 size={11} className="shrink-0 text-cyan-400" />
                <span className="truncate">{link.label}</span>
                <ExternalLink size={10} className="shrink-0 opacity-75" />
              </a>
            ))}
          </div>
        )}

        {/* Bottom Toolbar row */}
        <div className="flex items-center justify-between mt-2 pt-2 border-t border-white/[0.06]">
          {/* Left Actions: Attach, Mic, Mode Selector */}
          <div className="flex items-center gap-1.5">
            <ChatIconButton
              tooltip="Attach documents (PDF, TXT, MD, JSON)"
              icon={<Paperclip size={15} />}
              onClick={() => fileInputRef.current?.click()}
              disabled={isUploading || disabled}
              isLoading={isUploading}
              aria-label="Attach documents"
            />

            <ChatIconButton
              tooltip={
                isTranscribing
                  ? "Transcribing with Whisper..."
                  : isRecording
                  ? "Recording... (Click to transcribe)"
                  : "Voice input (Whisper)"
              }
              icon={<Mic size={15} className={isRecording ? "text-red-400 animate-pulse" : ""} />}
              onClick={toggleRecording}
              disabled={isTranscribing || disabled}
              isLoading={isTranscribing}
              aria-label={isRecording ? "Stop recording and transcribe" : "Voice input with Whisper"}
              className={
                isRecording
                  ? "bg-red-500/20 text-red-400 border-red-500/40 hover:bg-red-500/30 shadow-[0_0_10px_rgba(239,68,68,0.4)]"
                  : ""
              }
            />

            {/* Mode Trigger: 'Plan: v3.2' / 'Build: v3.2' */}
            <CommonDropdown<"plan" | "build">
              value={mode}
              onChange={(next) => {
                setInternalMode(next);
                onModeChange?.(next);
                setIsDropdownOpen(false);
              }}
              open={isDropdownOpen}
              onOpenChange={setIsDropdownOpen}
              options={[
                { value: 'plan', label: 'Plan', description: 'Discuss before building' },
                { value: 'build', label: 'Build', description: 'Make changes directly' },
              ]}
              side="top"
              align="start"
              sideOffset={8}
              trigger={
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  className="h-7 px-3 text-[11px] font-mono text-neutral-300 hover:text-white bg-gradient-to-b from-[#151A27] to-[#0E121B] hover:from-[#1A2132] hover:to-[#121723] border border-white/[0.08] rounded-full shadow-[0_2px_5px_rgba(0,0,0,0.4),inset_0_1px_0_rgba(255,255,255,0.12),inset_0_-1px_0_rgba(0,0,0,0.4)] flex items-center gap-1.5 cursor-pointer transition-all active:translate-y-px"
                >
                  <span>{mode === 'plan' ? 'Plan' : 'Build'}</span>
                  <ChevronDown size={11} className="text-neutral-400" />
                </Button>
              }
            />

            {/* Model Tier Selector: Standard (Free) vs Pro (Locked / Request Access) */}
            <ModelTierSelector disabled={disabled} />

            {/* Recording indicator */}
            {isRecording && (
              <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-red-500/10 border border-red-500/30 text-xs text-red-400 font-mono animate-pulse mr-1">
                <span className="size-2 rounded-full bg-red-500 shadow-[0_0_6px_#ef4444]" />
                <span>REC {Math.floor(recordingSeconds / 60)}:{String(recordingSeconds % 60).padStart(2, '0')}</span>
              </div>
            )}

            {/* Transcribing indicator */}
            {isTranscribing && (
              <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-xs text-cyan-300 mr-1 animate-pulse">
                <Loader2 size={12} className="animate-spin text-cyan-400" />
                <span className="text-[11px] font-medium font-mono">Transcribing...</span>
              </div>
            )}
          </div>

          {/* Right Action: Send Arrow or Stop Button */}
          <div className="flex items-center gap-2">
            {isGenerating ? (
              <ChatIconButton
                type="button"
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  onStop?.();
                }}
                tooltip="Stop generating (Esc)"
                icon={<Square size={11} className="fill-red-400 text-red-400" />}
                className="bg-red-500/15 border-red-500/35 hover:bg-red-500/25 hover:border-red-500/50 shadow-[0_0_10px_rgba(239,68,68,0.25)] text-red-400 active:scale-95"
                aria-label="Stop generating"
              />
            ) : quotaExhausted ? (
              <ChatIconButton
                type="button"
                onClick={() => setRequestModalOpen(true)}
                tooltip="Request Pro access to unlock unlimited builds"
                icon={<Lock size={13} className="text-amber-300" />}
                className="bg-amber-500/15 border-amber-400/40 hover:bg-amber-500/25 text-amber-200 shadow-[0_0_10px_rgba(245,158,11,0.2)]"
                aria-label="Request Pro access"
              />
            ) : (
              <ChatIconButton
                type="submit"
                tooltip="Send prompt (Enter)"
                icon={<ArrowUp size={15} className="stroke-[2.5]" />}
                disabled={isSendDisabled}
                active={canSend}
                variant={canSend ? "gradient" : "default"}
                aria-label="Send prompt"
              />
            )}
          </div>
        </div>
      </form>

      {/* Enlarged image preview modal */}
      <ImagePreviewModal
        isOpen={!!enlargedImage}
        imageUrl={enlargedImage}
        onClose={() => setEnlargedImage(null)}
      />

      {/* Pasted .txt content preview dialog */}
      <CommonDialog
        open={Boolean(previewTextFile && textPreviews[previewTextFile])}
        onOpenChange={(open) => {
          if (!open) setPreviewTextFile(null);
        }}
        title={previewTextFile || 'Pasted text'}
        description={
          previewTextFile && textPreviews[previewTextFile]
            ? `${textPreviews[previewTextFile].chars.toLocaleString()} characters · ${textPreviews[previewTextFile].lines.toLocaleString()} lines`
            : undefined
        }
        icon={<FileText size={16} className="text-cyan-400" />}
        maxWidth="xl"
      >
        <pre className="max-h-[60vh] overflow-auto rounded-xl bg-[#0B0E14] border border-white/[0.08] p-4 text-xs font-mono text-neutral-200 whitespace-pre-wrap break-words leading-relaxed">
          {previewTextFile ? textPreviews[previewTextFile]?.content : ''}
        </pre>
      </CommonDialog>
    </div>
  );
}
