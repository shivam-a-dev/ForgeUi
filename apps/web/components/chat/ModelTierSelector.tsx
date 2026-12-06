'use client';

import * as React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Check,
  CheckCircle2,
  ChevronDown,
  Clock,
  Loader2,
  Lock,
  Sparkles,
  Zap,
} from 'lucide-react';
import { useAuthProfile } from '@/hooks/useAuthProfile';
import { useModelTierStore } from '@/store/modelTierStore';
import { requestProAccess } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { CommonDialog } from '@/components/ui/common-dialog';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { cn } from 'cn';

export function ModelTierSelector({ disabled = false }: { disabled?: boolean }) {
  const queryClient = useQueryClient();
  const {
    profile,
    proAccess,
    isUnlimited,
    buildLimit,
    buildsRemaining,
    quotaExhausted,
    accessRequestStatus,
  } = useAuthProfile();
  const modelTier = useModelTierStore((s) => s.modelTier);
  const setModelTier = useModelTierStore((s) => s.setModelTier);
  const requestModalOpen = useModelTierStore((s) => s.requestModalOpen);
  const setRequestModalOpen = useModelTierStore((s) => s.setRequestModalOpen);

  const [menuOpen, setMenuOpen] = React.useState(false);
  const [companyName, setCompanyName] = React.useState('');
  const [note, setNote] = React.useState('');
  const [requestError, setRequestError] = React.useState<string | null>(null);
  const [justSubmitted, setJustSubmitted] = React.useState(false);

  const requestMutation = useMutation({
    mutationFn: ({ company, userNote }: { company: string; userNote: string }) =>
      requestProAccess(company, userNote),
    onSuccess: (res) => {
      setRequestError(null);
      setJustSubmitted(true);
      setCompanyName('');
      setNote('');
      queryClient.invalidateQueries({ queryKey: ['auth-profile'] });
      if (res.pro_access) {
        setModelTier('pro', true);
      }
    },
    onError: (err: unknown) => {
      const msg = err instanceof Error ? err.message : 'Unable to submit request. Please try again.';
      setRequestError(msg);
    },
  });

  const handleSubmitRequest = () => {
    const cleanedCompany = companyName.trim();
    if (cleanedCompany.length < 2) {
      setRequestError('Please enter your company or organization name.');
      return;
    }
    setRequestError(null);
    requestMutation.mutate({ company: cleanedCompany, userNote: note });
  };

  const isProSelected = modelTier === 'pro' && proAccess;
  const isPending = accessRequestStatus === 'pending' || justSubmitted;

  const handleSelectPro = () => {
    setMenuOpen(false);
    if (proAccess) {
      setModelTier('pro', true);
    } else {
      setRequestError(null);
      setRequestModalOpen(true);
    }
  };

  const pillLabel = isUnlimited
    ? isProSelected
      ? 'Pro · Unlimited'
      : 'Standard · Unlimited'
    : quotaExhausted
      ? `0/${buildLimit} left · Unlock Pro`
      : profile && buildsRemaining !== null
        ? `Beta · ${buildsRemaining}/${buildLimit} left`
        : 'Beta';

  return (
    <>
      <DropdownMenu open={menuOpen} onOpenChange={setMenuOpen}>
        <DropdownMenuTrigger
          disabled={disabled}
          className={cn(
            'h-7 px-2.5 text-[11px] font-mono rounded-full flex items-center gap-1.5 cursor-pointer transition-all outline-none active:translate-y-px disabled:opacity-50 disabled:cursor-not-allowed border',
            isProSelected
              ? 'text-cyan-200 bg-gradient-to-r from-indigo-500/25 via-blue-500/20 to-cyan-500/25 border-cyan-400/40 shadow-[0_0_12px_rgba(34,211,238,0.18)]'
              : quotaExhausted
                ? 'text-amber-200 bg-amber-500/15 hover:bg-amber-500/20 border-amber-400/40 shadow-[0_0_12px_rgba(245,158,11,0.18)]'
                : 'text-neutral-300 hover:text-white bg-gradient-to-b from-[#151A27] to-[#0E121B] hover:from-[#1A2132] hover:to-[#121723] border-white/[0.08] shadow-[0_2px_5px_rgba(0,0,0,0.4),inset_0_1px_0_rgba(255,255,255,0.12),inset_0_-1px_0_rgba(0,0,0,0.4)]'
          )}
        >
          {isProSelected ? (
            <Sparkles className="size-3 text-cyan-300 shrink-0" />
          ) : quotaExhausted ? (
            <Lock className="size-3 text-amber-300 shrink-0" />
          ) : (
            <Zap className="size-3 text-emerald-400 shrink-0" />
          )}
          <span>{pillLabel}</span>
          <ChevronDown className="size-3 text-neutral-400 shrink-0" />
        </DropdownMenuTrigger>

        <DropdownMenuContent
          side="top"
          align="start"
          sideOffset={8}
          className="w-[290px] p-1.5 rounded-2xl bg-[#111520]/95 backdrop-blur-xl border border-white/[0.1] text-white shadow-[0_20px_50px_rgba(0,0,0,0.7)] ring-0"
        >
          {/* Option 1: Standard (Public Beta Quota) */}
          <DropdownMenuItem
            onClick={() => {
              setModelTier('free', true);
              setMenuOpen(false);
            }}
            className={cn(
              'flex items-start justify-between gap-2.5 rounded-xl px-2.5 py-2.5 cursor-pointer transition-colors',
              !isProSelected
                ? 'bg-white/[0.08] text-white focus:bg-white/[0.1]'
                : 'text-neutral-300 focus:bg-white/[0.06] focus:text-white'
            )}
          >
            <div className="flex items-start gap-2.5 min-w-0">
              <Zap className="size-4 text-emerald-400 shrink-0 mt-0.5" />
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-xs font-semibold text-white">Standard</span>
                  {isUnlimited ? (
                    <span className="rounded-md bg-emerald-500/15 border border-emerald-400/25 px-1.5 py-0.5 text-[9px] font-mono uppercase text-emerald-300 leading-none">
                      Unlimited
                    </span>
                  ) : quotaExhausted ? (
                    <span className="rounded-md bg-amber-500/15 border border-amber-400/30 px-1.5 py-0.5 text-[9px] font-mono uppercase text-amber-300 leading-none">
                      0/{buildLimit} left
                    </span>
                  ) : (
                    <span className="rounded-md bg-emerald-500/15 border border-emerald-400/25 px-1.5 py-0.5 text-[9px] font-mono uppercase text-emerald-300 leading-none">
                      {buildsRemaining ?? buildLimit}/{buildLimit} Beta builds
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-neutral-400 mt-0.5 leading-snug">
                  Full flagship multi-file codegen &amp; visual QA refinement. Failed runs never count.
                </p>
              </div>
            </div>
            {!isProSelected && <Check className="size-3.5 text-cyan-400 shrink-0 mt-0.5" />}
          </DropdownMenuItem>

          {/* Option 2: Pro (Unlimited Builds — Unlocked or Locked with Request Access) */}
          <DropdownMenuItem
            onClick={(e) => {
              e.preventDefault();
              handleSelectPro();
            }}
            className={cn(
              'mt-1 flex items-start justify-between gap-2.5 rounded-xl px-2.5 py-2.5 cursor-pointer transition-colors',
              isProSelected
                ? 'bg-gradient-to-r from-indigo-500/20 to-cyan-500/15 border border-cyan-400/25 text-white focus:bg-indigo-500/25'
                : 'text-neutral-300 focus:bg-white/[0.06] focus:text-white'
            )}
          >
            <div className="flex items-start gap-2.5 min-w-0">
              {proAccess ? (
                <Sparkles className="size-4 text-cyan-300 shrink-0 mt-0.5" />
              ) : (
                <Lock className="size-4 text-amber-300 shrink-0 mt-0.5" />
              )}
              <div className="min-w-0">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-xs font-semibold text-white">Pro</span>
                  {proAccess ? (
                    <span className="rounded-md bg-cyan-500/15 border border-cyan-400/30 px-1.5 py-0.5 text-[9px] font-mono uppercase text-cyan-300 leading-none">
                      Unlimited
                    </span>
                  ) : isPending ? (
                    <span className="inline-flex items-center gap-1 rounded-md bg-amber-500/15 border border-amber-400/30 px-1.5 py-0.5 text-[9px] font-mono uppercase text-amber-300 leading-none">
                      <Clock className="size-2.5" />
                      Requested
                    </span>
                  ) : (
                    <span className="rounded-md bg-white/[0.07] border border-white/[0.12] px-1.5 py-0.5 text-[9px] font-mono uppercase text-neutral-300 leading-none">
                      Request Access
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-neutral-400 mt-0.5 leading-snug">
                  Unlimited builds &amp; priority frontier model access
                </p>
              </div>
            </div>
            {isProSelected ? (
              <Check className="size-3.5 text-cyan-400 shrink-0 mt-0.5" />
            ) : !proAccess ? (
              <Lock className="size-3 text-neutral-500 shrink-0 mt-0.5" />
            ) : null}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Clean Request Pro Model Access Modal */}
      <CommonDialog
        open={requestModalOpen}
        onOpenChange={(open) => {
          if (!requestMutation.isPending) {
            setRequestModalOpen(open);
            if (!open) setRequestError(null);
          }
        }}
        title="Pro Model Access"
        icon={<Lock size={17} className="text-cyan-400" />}
        description={
          quotaExhausted
            ? `You've used all ${buildLimit} Public Beta builds. Request Pro access and we'll unlock unlimited builds for your account.`
            : "Unlimited builds and priority frontier models are currently gated during Public Beta. Request access and we'll unlock them for your account."
        }
        maxWidth="sm"
        footer={
          isPending ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setRequestModalOpen(false)}
              className="text-neutral-200 hover:text-white cursor-pointer"
            >
              Close
            </Button>
          ) : (
            <>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setRequestModalOpen(false)}
                disabled={requestMutation.isPending}
                className="text-neutral-400 hover:text-white cursor-pointer"
              >
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                variant="electric"
                disabled={requestMutation.isPending || companyName.trim().length < 2}
                onClick={handleSubmitRequest}
                className="rounded-xl cursor-pointer"
              >
                {requestMutation.isPending ? (
                  <>
                    <Loader2 className="size-3.5 mr-1.5 animate-spin" />
                    Submitting...
                  </>
                ) : (
                  <>
                    <Sparkles className="size-3.5 mr-1.5" />
                    Request Access
                  </>
                )}
              </Button>
            </>
          )
        }
      >
        {isPending ? (
          <div className="rounded-2xl border border-emerald-400/25 bg-emerald-500/10 p-4 flex items-start gap-3">
            <CheckCircle2 className="size-5 text-emerald-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-semibold text-white">Access request received</p>
              <p className="text-xs text-neutral-300 mt-1 leading-relaxed">
                Your account is in the queue for Pro access. Once approved, unlimited builds will unlock automatically right here in your toolbar.
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-3 text-xs text-neutral-300 space-y-1.5">
              <p className="font-medium text-white">Included with Pro access:</p>
              <p className="text-neutral-400">
                • Unlimited multi-file React &amp; Tailwind builds with no Beta cap
              </p>
              <p className="text-neutral-400">
                • Priority flagship codegen &amp; vision-guided visual critic refinement
              </p>
            </div>

            <div>
              <label className="block text-xs font-medium text-neutral-200 mb-1.5">
                Company / Organization <span className="text-rose-400">*</span>
              </label>
              <Input
                type="text"
                value={companyName}
                onChange={(e) => {
                  setCompanyName(e.target.value);
                  if (requestError) setRequestError(null);
                }}
                maxLength={120}
                required
                placeholder="e.g., Stripe, Vercel, Acme Corp"
                className="h-9 bg-[#0B0F19] border-white/[0.1] text-sm text-white placeholder:text-neutral-500 rounded-xl"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-neutral-300 mb-1.5">
                What are you exploring or building? <span className="text-neutral-500">(optional)</span>
              </label>
              <Textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={300}
                rows={3}
                placeholder="e.g., Evaluating ForgeUI for UI prototyping..."
                className="bg-[#0B0F19] border-white/[0.1] text-sm text-white placeholder:text-neutral-500 rounded-xl resize-none"
              />
            </div>

            {requestError && (
              <p className="text-xs text-rose-400">{requestError}</p>
            )}
          </div>
        )}
      </CommonDialog>
    </>
  );
}
