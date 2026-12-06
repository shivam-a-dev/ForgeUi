'use client';

import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { getAuthProfile, type AuthProfileResponse } from '@/lib/api';
import { useModelTierStore } from '@/store/modelTierStore';

export function useAuthProfile() {
  const modelTier = useModelTierStore((s) => s.modelTier);
  const hasUserSelectedTier = useModelTierStore((s) => s.hasUserSelectedTier);
  const setModelTier = useModelTierStore((s) => s.setModelTier);

  const query = useQuery<AuthProfileResponse>({
    queryKey: ['auth-profile'],
    queryFn: getAuthProfile,
    staleTime: 60 * 1000,
    retry: 1,
  });

  // Sync client tier with server entitlements:
  // - Never allow 'pro' if backend says pro_access is false
  // - Default unlocked Pro/Admin users directly onto 'pro' unless they explicitly chose otherwise
  useEffect(() => {
    if (!query.data) return;
    if (!query.data.pro_access && modelTier === 'pro') {
      setModelTier('free');
    } else if (query.data.pro_access && !hasUserSelectedTier && modelTier !== 'pro') {
      setModelTier('pro');
    }
  }, [query.data, modelTier, hasUserSelectedTier, setModelTier]);

  const proAccess = Boolean(query.data?.pro_access);
  const isAdmin = Boolean(query.data?.is_admin);
  const isUnlimited = Boolean(query.data?.is_unlimited ?? (proAccess || isAdmin));
  const buildsUsed = query.data?.builds_used ?? 0;
  const buildLimit = query.data?.build_limit ?? 3;
  const buildsRemaining = isUnlimited
    ? null
    : (query.data?.builds_remaining ?? Math.max(0, buildLimit - buildsUsed));
  const quotaExhausted = Boolean(
    query.data && !isUnlimited && buildsRemaining !== null && buildsRemaining <= 0
  );

  return {
    ...query,
    profile: query.data ?? null,
    proAccess,
    isAdmin,
    isUnlimited,
    buildsUsed,
    buildLimit,
    buildsRemaining,
    quotaExhausted,
    accessRequestStatus: query.data?.access_request_status ?? 'none',
  };
}
