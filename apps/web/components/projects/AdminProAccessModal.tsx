'use client';

import * as React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Building2,
  Check,
  Clock,
  Loader2,
  ShieldCheck,
  Sparkles,
  UserPlus,
  X,
} from 'lucide-react';
import {
  decideAdminProRequest,
  grantAdminProAccess,
  listAdminProRequests,
  type AdminProAccessRequest,
} from '@/lib/api';
import { CommonDialog } from '@/components/ui/common-dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { cn } from 'cn';

interface AdminProAccessModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AdminProAccessModal({ open, onOpenChange }: AdminProAccessModalProps) {
  const queryClient = useQueryClient();
  const [grantEmail, setGrantEmail] = React.useState('');
  const [grantCompany, setGrantCompany] = React.useState('');
  const [grantNote, setGrantNote] = React.useState('');
  const [feedback, setFeedback] = React.useState<string | null>(null);

  const { data: requests = [], isLoading } = useQuery<AdminProAccessRequest[]>({
    queryKey: ['admin-pro-requests'],
    queryFn: listAdminProRequests,
    enabled: open,
    staleTime: 10 * 1000,
  });

  const decisionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'approve' | 'reject' | 'revoke' }) =>
      decideAdminProRequest(id, action),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-pro-requests'] });
    },
  });

  const grantMutation = useMutation({
    mutationFn: () => grantAdminProAccess(grantEmail, grantCompany, grantNote),
    onSuccess: (res) => {
      setFeedback(`Granted Pro access to ${res.email}`);
      setGrantEmail('');
      setGrantCompany('');
      setGrantNote('');
      queryClient.invalidateQueries({ queryKey: ['admin-pro-requests'] });
    },
    onError: (err: unknown) => {
      setFeedback(err instanceof Error ? err.message : 'Failed to grant access.');
    },
  });

  const handleGrantSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!grantEmail.trim() || grantMutation.isPending) return;
    setFeedback(null);
    grantMutation.mutate();
  };

  return (
    <CommonDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Pro Model Access Requests"
      icon={<ShieldCheck size={18} className="text-cyan-400" />}
      description="Approve requests or pre-approve an email address before they even sign in."
      maxWidth="lg"
    >
      <div className="space-y-5">
        {/* Quick Pre-Approve Form */}
        <form
          onSubmit={handleGrantSubmit}
          className="rounded-2xl border border-white/[0.08] bg-[#0B0F18] p-3.5 space-y-2.5"
        >
          <div className="flex items-center gap-1.5 text-xs font-medium text-neutral-200">
            <UserPlus className="size-3.5 text-cyan-400" />
            <span>Pre-approve or unlock by email</span>
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <Input
              type="email"
              value={grantEmail}
              onChange={(e) => setGrantEmail(e.target.value)}
              placeholder="name@company.com"
              className="flex-1 h-9 bg-[#111624] border-white/[0.1] text-xs text-white rounded-xl"
              required
            />
            <Input
              type="text"
              value={grantCompany}
              onChange={(e) => setGrantCompany(e.target.value)}
              placeholder="Company"
              className="sm:w-32 h-9 bg-[#111624] border-white/[0.1] text-xs text-white rounded-xl"
            />
            <Input
              type="text"
              value={grantNote}
              onChange={(e) => setGrantNote(e.target.value)}
              placeholder="Optional note"
              className="sm:w-32 h-9 bg-[#111624] border-white/[0.1] text-xs text-white rounded-xl"
            />
            <Button
              type="submit"
              size="sm"
              variant="electric"
              disabled={!grantEmail.trim() || grantMutation.isPending}
              className="h-9 rounded-xl px-4 shrink-0 cursor-pointer"
            >
              {grantMutation.isPending ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <>
                  <Sparkles className="size-3.5 mr-1.5" />
                  Grant
                </>
              )}
            </Button>
          </div>
          {feedback && <p className="text-[11px] text-cyan-300">{feedback}</p>}
        </form>

        {/* Requests List */}
        <div className="space-y-2 max-h-[340px] overflow-y-auto pr-1">
          {isLoading ? (
            <div className="flex items-center justify-center py-8 text-xs text-neutral-400 gap-2">
              <Loader2 className="size-4 animate-spin text-cyan-400" />
              Loading requests...
            </div>
          ) : requests.length === 0 ? (
            <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] py-8 text-center text-xs text-neutral-500">
              No access requests yet. Pre-approve an email above or wait for users to click Request Access.
            </div>
          ) : (
            requests.map((req) => {
              const isBusy =
                decisionMutation.isPending && decisionMutation.variables?.id === req.id;

              return (
                <div
                  key={req.id}
                  className="rounded-2xl border border-white/[0.08] bg-[#0D111C] p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-semibold text-white truncate">
                        {req.full_name || req.email}
                      </span>
                      {req.company_name && (
                        <span className="inline-flex items-center gap-1 rounded-md bg-indigo-500/15 border border-indigo-400/30 px-2 py-0.5 text-[10px] font-medium text-indigo-200">
                          <Building2 className="size-2.5 text-indigo-300" />
                          {req.company_name}
                        </span>
                      )}
                      <span
                        className={cn(
                          'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-mono uppercase border',
                          req.status === 'pending' &&
                            'bg-amber-500/15 border-amber-400/30 text-amber-300',
                          req.status === 'approved' &&
                            'bg-emerald-500/15 border-emerald-400/30 text-emerald-300',
                          req.status === 'rejected' &&
                            'bg-rose-500/15 border-rose-400/30 text-rose-300'
                        )}
                      >
                        {req.status === 'pending' && <Clock className="size-2.5" />}
                        {req.status}
                      </span>
                    </div>
                    <p className="text-[11px] font-mono text-neutral-400 truncate mt-0.5">
                      {req.email}
                    </p>
                    {req.note && (
                      <p className="text-[11px] text-neutral-300 mt-1.5 bg-white/[0.03] rounded-lg px-2.5 py-1.5 border border-white/[0.05]">
                        &ldquo;{req.note}&rdquo;
                      </p>
                    )}
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    {req.status !== 'approved' && (
                      <Button
                        type="button"
                        size="xs"
                        disabled={isBusy}
                        onClick={() => decisionMutation.mutate({ id: req.id, action: 'approve' })}
                        className="h-7 px-2.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-400/35 text-emerald-200 text-[11px] cursor-pointer"
                      >
                        {isBusy ? (
                          <Loader2 className="size-3 animate-spin" />
                        ) : (
                          <>
                            <Check className="size-3 mr-1" />
                            Approve
                          </>
                        )}
                      </Button>
                    )}
                    {req.status === 'pending' && (
                      <Button
                        type="button"
                        size="xs"
                        variant="ghost"
                        disabled={isBusy}
                        onClick={() => decisionMutation.mutate({ id: req.id, action: 'reject' })}
                        className="h-7 px-2.5 rounded-lg text-rose-300 hover:bg-rose-500/15 text-[11px] cursor-pointer"
                      >
                        <X className="size-3 mr-1" />
                        Reject
                      </Button>
                    )}
                    {req.status === 'approved' && (
                      <Button
                        type="button"
                        size="xs"
                        variant="ghost"
                        disabled={isBusy}
                        onClick={() => decisionMutation.mutate({ id: req.id, action: 'revoke' })}
                        className="h-7 px-2.5 rounded-lg text-neutral-400 hover:text-rose-300 hover:bg-rose-500/15 text-[11px] cursor-pointer"
                      >
                        Revoke
                      </Button>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </CommonDialog>
  );
}
