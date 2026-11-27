// hooks/useVoiceRecorder.ts
'use client';

import { useState, useRef, useEffect, useCallback } from 'react';
import { useMutation } from '@tanstack/react-query';
import { transcribeAudio } from '@/lib/api';

export interface UseVoiceRecorderOptions {
  onTranscribeSuccess?: (text: string) => void;
  onError?: (error: Error) => void;
}

export function useVoiceRecorder({ onTranscribeSuccess, onError }: UseVoiceRecorderOptions = {}) {
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const timerIntervalRef = useRef<NodeJS.Timeout | null>(null);

  const transcribeMutation = useMutation({
    mutationFn: transcribeAudio,
    onSuccess: (transcribedText) => {
      if (transcribedText) {
        onTranscribeSuccess?.(transcribedText);
      }
    },
    onError: (err: unknown) => {
      console.error('[useVoiceRecorder] Transcription error:', err);
      onError?.(err instanceof Error ? err : new Error(String(err)));
    },
  });

  // Timer counter during voice recording
  useEffect(() => {
    if (isRecording) {
      timerIntervalRef.current = setInterval(() => {
        setRecordingSeconds((prev) => prev + 1);
      }, 1000);
    } else {
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
    }
    return () => {
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
      }
    };
  }, [isRecording]);

  const toggleRecording = useCallback(async () => {
    if (isRecording) {
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
      setIsRecording(false);
      return;
    }

    try {
      if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
        throw new Error('Microphone access is not supported on this browser or origin.');
      }

      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      audioChunksRef.current = [];

      let mimeType = '';
      if (typeof MediaRecorder !== 'undefined') {
        if (MediaRecorder.isTypeSupported('audio/webm;codecs=opus')) {
          mimeType = 'audio/webm;codecs=opus';
        } else if (MediaRecorder.isTypeSupported('audio/webm')) {
          mimeType = 'audio/webm';
        } else if (MediaRecorder.isTypeSupported('audio/mp4')) {
          mimeType = 'audio/mp4';
        }
      }

      const mediaRecorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = () => {
        if (streamRef.current) {
          streamRef.current.getTracks().forEach((track) => track.stop());
          streamRef.current = null;
        }

        const chunks = audioChunksRef.current;
        if (!chunks || chunks.length === 0) return;

        const audioBlob = new Blob(chunks, { type: mimeType || 'audio/webm' });
        if (audioBlob.size < 200) return; // Discard accidental empty taps

        transcribeMutation.mutate(audioBlob);
      };

      setRecordingSeconds(0);
      mediaRecorder.start(250);
      setIsRecording(true);
    } catch (err: unknown) {
      console.error('[useVoiceRecorder] Microphone permission error:', err);
      onError?.(err instanceof Error ? err : new Error(String(err)));
      setIsRecording(false);
    }
  }, [isRecording, onError, transcribeMutation]);

  return {
    isRecording,
    isTranscribing: transcribeMutation.isPending,
    recordingSeconds,
    toggleRecording,
  };
}
