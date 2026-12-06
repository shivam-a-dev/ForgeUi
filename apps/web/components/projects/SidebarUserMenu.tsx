'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { LogOut, Loader2, ShieldCheck } from 'lucide-react';
import { createSupabaseBrowserClient } from '@/lib/supabase/client';
import { useProjectStore } from '@/store/projectStore';
import { useGenerationStore } from '@/store/generationStore';
import { useModelTierStore } from '@/store/modelTierStore';
import { listAdminProRequests } from '@/lib/api';
import { AdminProAccessModal } from '@/components/projects/AdminProAccessModal';
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from '@/components/ui/dropdown-menu';
import { cn } from 'cn';

interface AuthUserSummary {
  email: string;
  displayName: string;
  avatarUrl: string | null;
  initial: string;
  isAdmin: boolean;
}

function deriveUserSummary(
  user: {
    email?: string | null;
    user_metadata?: Record<string, unknown>;
  } | null,
  role?: string | null
): AuthUserSummary | null {
  if (!user) return null;
  const meta = user.user_metadata ?? {};
  const email = user.email ?? '';
  const rawName =
    (typeof meta.full_name === 'string' && meta.full_name.trim()) ||
    (typeof meta.name === 'string' && meta.name.trim()) ||
    (typeof meta.user_name === 'string' && meta.user_name.trim()) ||
    (typeof meta.preferred_username === 'string' && meta.preferred_username.trim()) ||
    (email ? email.split('@')[0] : 'Account');

  const avatarUrl =
    (typeof meta.avatar_url === 'string' && meta.avatar_url.trim()) ||
    (typeof meta.picture === 'string' && meta.picture.trim()) ||
    null;

  const initial = (rawName.trim()[0] || email[0] || 'U').toUpperCase();

  return {
    email,
    displayName: rawName,
    avatarUrl,
    initial,
    isAdmin: role === 'admin',
  };
}

function UserAvatar({
  user,
  size = 'sm',
  avatarFailed,
  onAvatarError,
}: {
  user: AuthUserSummary | null;
  size?: 'sm' | 'md';
  avatarFailed: boolean;
  onAvatarError: () => void;
}) {
  const sizeClass = size === 'md' ? 'size-9 text-sm' : 'size-7 text-xs';

  if (user?.avatarUrl && !avatarFailed) {
    return (
      <img
        src={user.avatarUrl}
        alt={user.displayName}
        referrerPolicy="no-referrer"
        onError={onAvatarError}
        className={cn(
          sizeClass,
          'rounded-full object-cover ring-1 ring-white/15 shrink-0'
        )}
      />
    );
  }

  return (
    <span
      className={cn(
        sizeClass,
        'rounded-full flex items-center justify-center font-semibold text-white shrink-0',
        'bg-gradient-to-br from-[#6366F1] via-[#4F7CF6] to-[#22D3EE]',
        'shadow-[0_0_12px_rgba(79,124,246,0.35),inset_0_1px_0_rgba(255,255,255,0.28)]'
      )}
    >
      {user?.initial ?? 'U'}
    </span>
  );
}

export function SidebarUserMenu() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [isSigningOut, setIsSigningOut] = React.useState(false);
  const [avatarFailed, setAvatarFailed] = React.useState(false);
  const [open, setOpen] = React.useState(false);
  const [adminModalOpen, setAdminModalOpen] = React.useState(false);

  const { data: user } = useQuery<AuthUserSummary | null>({
    queryKey: ['auth-user'],
    queryFn: async () => {
      const supabase = createSupabaseBrowserClient();
      const { data } = await supabase.auth.getUser();
      if (!data.user) return null;
      const { data: profile } = await supabase
        .from('profiles')
        .select('role')
        .eq('id', data.user.id)
        .maybeSingle();
      return deriveUserSummary(data.user, profile?.role ?? null);
    },
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

  const { data: adminRequests = [] } = useQuery({
    queryKey: ['admin-pro-requests'],
    queryFn: listAdminProRequests,
    enabled: Boolean(user?.isAdmin),
    staleTime: 30 * 1000,
    retry: false,
  });

  const pendingRequestCount = React.useMemo(
    () => adminRequests.filter((r) => r.status === 'pending').length,
    [adminRequests]
  );

  // Reset image error state if the user changes
  React.useEffect(() => {
    setAvatarFailed(false);
  }, [user?.avatarUrl]);

  const handleSignOut = async () => {
    if (isSigningOut) return;
    setIsSigningOut(true);
    try {
      const supabase = createSupabaseBrowserClient();
      await supabase.auth.signOut();
      queryClient.clear();
      useProjectStore.setState({ projects: [] });
      useGenerationStore.setState({ runs: {} });
      useModelTierStore.setState({ modelTier: 'free' });
      setOpen(false);
      router.replace('/login');
      router.refresh();
    } catch (error) {
      console.error('Failed to sign out:', error);
      setIsSigningOut(false);
    }
  };

  return (
    <div className="px-3 py-2.5 border-t border-white/[0.07] bg-[#07090F]/90 flex items-center">
      <DropdownMenu open={open} onOpenChange={setOpen}>
        <DropdownMenuTrigger
          aria-label="Account menu"
          title={user?.displayName || 'Account'}
          className={cn(
            'group relative flex items-center justify-center size-9 rounded-xl cursor-pointer outline-none transition-all',
            'bg-[#111520] hover:bg-[#171C2B] border border-white/[0.08] hover:border-white/[0.16]',
            'shadow-[0_2px_10px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.06)]',
            'focus-visible:ring-2 focus-visible:ring-[#4F7CF6]/60',
            open && 'bg-[#171C2B] border-white/[0.18]'
          )}
        >
          <UserAvatar
            user={user ?? null}
            size="sm"
            avatarFailed={avatarFailed}
            onAvatarError={() => setAvatarFailed(true)}
          />
        </DropdownMenuTrigger>

        <DropdownMenuContent
          side="top"
          align="start"
          sideOffset={8}
          className="w-60 p-1.5 rounded-2xl bg-[#111520]/95 backdrop-blur-xl border border-white/[0.09] text-neutral-100 shadow-[0_20px_50px_rgba(0,0,0,0.65),inset_0_1px_0_rgba(255,255,255,0.06)] ring-0"
        >
          {/* User Identity Header */}
          <div className="flex items-center gap-3 px-2.5 py-2.5">
            <UserAvatar
              user={user ?? null}
              size="md"
              avatarFailed={avatarFailed}
              onAvatarError={() => setAvatarFailed(true)}
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5">
                <p className="text-[13px] font-semibold text-white truncate leading-tight">
                  {user?.displayName ?? 'ForgeUI User'}
                </p>
                {user?.isAdmin && (
                  <span className="shrink-0 rounded-md bg-cyan-500/15 border border-cyan-400/30 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-cyan-300 leading-none">
                    Admin
                  </span>
                )}
              </div>
              {user?.email && (
                <p className="text-[11px] text-neutral-400 truncate mt-0.5 leading-tight">
                  {user.email}
                </p>
              )}
            </div>
          </div>

          <DropdownMenuSeparator className="my-1 -mx-1.5 bg-white/[0.08]" />

          {/* Admin-Only Pro Access Requests Manager */}
          {user?.isAdmin && (
            <>
              <DropdownMenuItem
                onClick={(e) => {
                  e.preventDefault();
                  setOpen(false);
                  setAdminModalOpen(true);
                }}
                className="flex items-center justify-between gap-2.5 rounded-xl px-2.5 py-2 text-[13px] font-medium cursor-pointer transition-colors text-neutral-200 focus:bg-white/[0.07] focus:text-white"
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <ShieldCheck className="size-4 text-cyan-400 shrink-0" />
                  <span className="truncate">Pro Access</span>
                </span>
                {pendingRequestCount > 0 && (
                  <span className="shrink-0 rounded-full bg-amber-500/20 border border-amber-400/35 px-1.5 py-0.5 text-[10px] font-mono font-semibold text-amber-300 leading-none">
                    {pendingRequestCount}
                  </span>
                )}
              </DropdownMenuItem>
              <DropdownMenuSeparator className="my-1 -mx-1.5 bg-white/[0.08]" />
            </>
          )}

          {/* Sign Out Action */}
          <DropdownMenuItem
            disabled={isSigningOut}
            onClick={(e) => {
              e.preventDefault();
              void handleSignOut();
            }}
            className={cn(
              'flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-[13px] font-medium cursor-pointer transition-colors',
              'text-neutral-200 focus:bg-white/[0.07] focus:text-white'
            )}
          >
            {isSigningOut ? (
              <Loader2 className="size-4 text-neutral-400 animate-spin" />
            ) : (
              <LogOut className="size-4 text-neutral-400" />
            )}
            <span>{isSigningOut ? 'Signing out...' : 'Sign out'}</span>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      {user?.isAdmin && (
        <AdminProAccessModal
          open={adminModalOpen}
          onOpenChange={setAdminModalOpen}
        />
      )}
    </div>
  );
}
