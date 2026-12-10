'use client';

import { useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import type { RealtimeChannel } from '@supabase/supabase-js';
import { createSupabaseBrowserClient } from '@/lib/supabase/client';
import {
  getProjectShareSettings,
  ProjectShareSettings,
} from '@/lib/api';
import { useAuthProfile } from '@/hooks/useAuthProfile';
import { useGenerationStore } from '@/store/generationStore';
import { streamService } from '@/services/streamService';

export type CollaborationBroadcastEvent =
  | 'generation_started'
  | 'generation_finished'
  | 'version_restored'
  | 'project_renamed'
  | 'collaborators_updated';

export interface OnlineMemberPresence {
  user_id: string;
  email: string;
  name: string;
  avatar_url?: string | null;
  activity: 'viewing' | 'generating';
}

export interface ProjectMemberView {
  id: string;
  user_id?: string | null;
  name: string;
  email: string;
  avatar_url?: string | null;
  role: 'owner' | 'editor' | 'viewer';
  pending: boolean;
  isOnline: boolean;
  activity: 'viewing' | 'generating';
}

// Active channel registry keyed by projectId so hooks/actions anywhere can broadcast events
const _activeChannels = new Map<string, RealtimeChannel>();

export async function broadcastProjectEvent(
  projectId: string | undefined,
  event: CollaborationBroadcastEvent,
  payload: Record<string, any> = {}
): Promise<void> {
  if (!projectId) return;
  const channel = _activeChannels.get(projectId);
  if (!channel) return;
  try {
    await channel.send({
      type: 'broadcast',
      event,
      payload: {
        ...payload,
        project_id: projectId,
        ts: Date.now(),
      },
    });
  } catch (err) {
    console.warn(`[Realtime] Failed to broadcast '${event}' on project:${projectId}:`, err);
  }
}

export function useProjectCollaboration(
  projectId?: string,
  options?: { isGenerating?: boolean }
) {
  const isGenerating = Boolean(options?.isGenerating);
  const queryClient = useQueryClient();
  const { profile } = useAuthProfile();
  const supabase = useMemo(() => createSupabaseBrowserClient(), []);

  const [authMeta, setAuthMeta] = useState<{
    id: string;
    email: string;
    name: string;
    avatar_url: string | null;
  } | null>(null);
  const [onlineList, setOnlineList] = useState<OnlineMemberPresence[]>([]);

  // 1. Fetch & cache share settings (owner + collaborators with avatar_url)
  const shareQuery = useQuery<ProjectShareSettings>({
    queryKey: ['project-share', projectId],
    queryFn: () => getProjectShareSettings(projectId!),
    enabled: Boolean(projectId),
    staleTime: 30 * 1000,
  });

  // Resolve authenticated Supabase user metadata (including Google/GitHub avatar_url)
  useEffect(() => {
    let cancelled = false;
    supabase.auth.getUser().then(({ data: { user } }) => {
      if (cancelled || !user) return;
      const meta = user.user_metadata || {};
      const email = (user.email || '').trim().toLowerCase();
      setAuthMeta({
        id: user.id,
        email,
        name:
          meta.full_name ||
          meta.name ||
          meta.user_name ||
          profile?.full_name ||
          email.split('@')[0] ||
          'Collaborator',
        avatar_url: meta.avatar_url || meta.picture || null,
      });
    });
    return () => {
      cancelled = true;
    };
  }, [supabase, profile?.full_name]);

  const identity = useMemo(() => {
    if (authMeta) return authMeta;
    if (!profile) return null;
    return {
      id: profile.id,
      email: (profile.email || '').trim().toLowerCase(),
      name: profile.full_name || profile.email.split('@')[0] || 'Collaborator',
      avatar_url: null as string | null,
    };
  }, [authMeta, profile]);

  // 2. Subscribe to Supabase Realtime channel (Presence + Broadcast)
  useEffect(() => {
    if (!projectId || !identity?.id) return;

    const channel = supabase.channel(`project:${projectId}`, {
      config: {
        presence: { key: identity.id },
        broadcast: { self: false },
      },
    });

    _activeChannels.set(projectId, channel);

    const syncPresence = () => {
      const state = channel.presenceState<OnlineMemberPresence>();
      const flattened: OnlineMemberPresence[] = [];
      const seenKeys = new Set<string>();
      for (const entries of Object.values(state)) {
        for (const item of entries) {
          const key = item.user_id || item.email;
          if (!key || seenKeys.has(key)) continue;
          seenKeys.add(key);
          flattened.push(item);
        }
      }
      setOnlineList(flattened);
    };

    channel
      .on('presence', { event: 'sync' }, syncPresence)
      .on('presence', { event: 'join' }, syncPresence)
      .on('presence', { event: 'leave' }, syncPresence)
      .on('broadcast', { event: 'generation_started' }, () => {
        queryClient.invalidateQueries({ queryKey: ['project-history', projectId] });
        if (!streamService.isStreaming(projectId)) {
          streamService.attachToStream(projectId);
        }
      })
      .on('broadcast', { event: 'generation_finished' }, () => {
        queryClient.invalidateQueries({ queryKey: ['project-history', projectId] });
        queryClient.invalidateQueries({ queryKey: ['projects'] });
      })
      .on('broadcast', { event: 'version_restored' }, ({ payload }) => {
        if (payload && (payload.generated_files || payload.react_code)) {
          useGenerationStore.getState().setArtifacts(projectId, {
            reactCode: payload.react_code ?? undefined,
            generatedFiles: payload.generated_files ?? undefined,
            generatedDependencies: payload.generated_dependencies || {},
            routes: payload.routes || [],
            screenshotUrl: payload.screenshot_url ?? undefined,
            suggestions: [],
          });
          useGenerationStore.getState().applyRestoredVersion(projectId, {
            reactCode: payload.react_code ?? null,
            generatedFiles: payload.generated_files ?? null,
            generatedDependencies: payload.generated_dependencies || {},
            routes: payload.routes || [],
            screenshotUrl: payload.screenshot_url ?? null,
          });
        }
        queryClient.invalidateQueries({ queryKey: ['project-history', projectId] });
      })
      .on('broadcast', { event: 'project_renamed' }, () => {
        queryClient.invalidateQueries({ queryKey: ['projects'] });
        queryClient.invalidateQueries({ queryKey: ['project-history', projectId] });
        queryClient.invalidateQueries({ queryKey: ['project-share', projectId] });
      })
      .on('broadcast', { event: 'collaborators_updated' }, () => {
        queryClient.invalidateQueries({ queryKey: ['project-share', projectId] });
        queryClient.invalidateQueries({ queryKey: ['projects'] });
      })
      .subscribe(async (status) => {
        if (status === 'SUBSCRIBED') {
          await channel.track({
            user_id: identity.id,
            email: identity.email,
            name: identity.name,
            avatar_url: identity.avatar_url,
            activity: isGenerating ? 'generating' : 'viewing',
          });
        }
      });

    return () => {
      if (_activeChannels.get(projectId) === channel) {
        _activeChannels.delete(projectId);
      }
      supabase.removeChannel(channel);
    };
  }, [projectId, identity?.id, supabase, queryClient]);

  // Keep presence activity updated ('viewing' vs 'generating') without re-subscribing
  useEffect(() => {
    if (!projectId || !identity?.id) return;
    const channel = _activeChannels.get(projectId);
    if (!channel) return;
    channel
      .track({
        user_id: identity.id,
        email: identity.email,
        name: identity.name,
        avatar_url: identity.avatar_url,
        activity: isGenerating ? 'generating' : 'viewing',
      })
      .catch(() => {});
  }, [projectId, identity, isGenerating]);

  // Merge share settings members with live presence state
  const onlineById = useMemo(() => {
    const map = new Map<string, OnlineMemberPresence>();
    for (const p of onlineList) {
      if (p.user_id) map.set(p.user_id, p);
      if (p.email) map.set(p.email.toLowerCase(), p);
    }
    return map;
  }, [onlineList]);

  const members: ProjectMemberView[] = useMemo(() => {
    const settings = shareQuery.data;
    if (!settings) return [];

    const ownerPresence =
      onlineById.get(settings.owner.id) ||
      (settings.owner.email ? onlineById.get(settings.owner.email.toLowerCase()) : undefined);

    const ownerRow: ProjectMemberView = {
      id: 'owner',
      user_id: settings.owner.id,
      name: settings.owner.name || 'Owner',
      email: settings.owner.email || '',
      avatar_url: settings.owner.avatar_url || ownerPresence?.avatar_url || null,
      role: 'owner',
      pending: false,
      isOnline: Boolean(ownerPresence) || identity?.id === settings.owner.id,
      activity: ownerPresence?.activity || 'viewing',
    };

    const collabRows: ProjectMemberView[] = (settings.collaborators || []).map((c) => {
      const pres =
        (c.user_id ? onlineById.get(c.user_id) : undefined) ||
        onlineById.get(c.email.toLowerCase());
      return {
        id: c.id,
        user_id: c.user_id || pres?.user_id || null,
        name: c.name,
        email: c.email,
        avatar_url: c.avatar_url || pres?.avatar_url || null,
        role: c.role,
        pending: c.pending,
        isOnline: Boolean(pres) || (Boolean(identity?.email) && identity?.email === c.email.toLowerCase()),
        activity: pres?.activity || 'viewing',
      };
    });

    return [ownerRow, ...collabRows];
  }, [shareQuery.data, onlineById, identity?.id, identity?.email]);

  const activeEditorName = useMemo(() => {
    const active = onlineList.find(
      (u) => u.activity === 'generating' && u.user_id !== identity?.id
    );
    return active?.name || null;
  }, [onlineList, identity?.id]);

  return {
    shareSettings: shareQuery.data ?? null,
    isLoadingShare: shareQuery.isLoading,
    members,
    onlineCount: members.filter((m) => m.isOnline).length,
    activeEditorName,
    accessRole: shareQuery.data?.access_role ?? 'owner',
  };
}
