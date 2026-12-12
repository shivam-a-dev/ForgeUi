// components/preview/github/GitHubAuthPrompt.tsx
'use client';

import { Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { GitHubLogoIcon } from '@/components/preview/github/GitHubLogoIcon';

export function GitHubAuthPrompt({
  oauthConfigured,
  busy,
  onSignIn,
}: {
  oauthConfigured: boolean;
  busy: boolean;
  onSignIn: () => void;
}) {
  return (
    <div className="flex flex-col items-center text-center py-7 px-3">
      <div className="relative mb-5 flex items-center justify-center">
        <div
          aria-hidden="true"
          className="absolute -inset-4 rounded-full opacity-55 blur-xl"
          style={{
            background:
              'radial-gradient(circle, rgba(99,102,241,0.38), rgba(34,211,238,0.22), transparent 70%)',
          }}
        />
        <div className="relative size-14 rounded-full bg-[#121827] border border-white/[0.12] flex items-center justify-center shadow-lg">
          <GitHubLogoIcon className="size-7" />
        </div>
      </div>

      <h4 className="text-sm font-semibold text-white">Sign in to GitHub</h4>
      <p className="mt-2 max-w-[295px] text-xs text-neutral-400 leading-relaxed">
        Signing in to GitHub gives you organized code storage, seamless collaboration with peers, and a clear way to track every change.
      </p>

      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={busy || !oauthConfigured}
        onClick={onSignIn}
        className="mt-5 h-9 px-4 rounded-xl bg-[#161E30] hover:bg-[#1E2942] border-white/[0.14] text-xs font-medium text-white cursor-pointer gap-2"
      >
        {busy ? (
          <Loader2 className="size-3.5 animate-spin text-cyan-300" />
        ) : (
          <GitHubLogoIcon className="size-3.5" />
        )}
        <span>{busy ? 'Waiting for GitHub...' : 'Sign in to GitHub to continue'}</span>
      </Button>

      {!oauthConfigured && (
        <p className="mt-3 text-[11px] text-amber-300/90 max-w-xs">
          Add <code className="font-mono">GITHUB_CLIENT_ID</code> and{' '}
          <code className="font-mono">GITHUB_CLIENT_SECRET</code> in{' '}
          <code className="font-mono">apps/api/.env</code> and restart the API server.
        </p>
      )}
    </div>
  );
}
