// app/(auth)/login/page.tsx
'use client';

import * as React from 'react';
import {
  ArrowRight,
  CheckCircle2,
  Loader2,
  Mail,
  Sparkles,
  AlertCircle,
  RotateCcw,
} from 'lucide-react';
import { createSupabaseBrowserClient } from '@/lib/supabase/client';
import { ForgeLogo } from '@/components/ui/forge-logo';
import { cn } from 'cn';

function GoogleIcon({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" className="shrink-0">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      />
    </svg>
  );
}

function GithubIcon({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className="shrink-0">
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"
      />
    </svg>
  );
}

interface PreviewScene {
  slug: string;
  version: string;
  prompt: string;
  verifiedText: string;
  chartLabel: string;
  chartDelta: string;
  metrics: { label: string; value: string; delta: string; positive?: boolean }[];
  linePath: string;
  areaPath: string;
  beacon: { x: number; y: number };
}

const PREVIEW_SCENES: PreviewScene[] = [
  {
    slug: 'atlas-analytics · live',
    version: 'v3',
    prompt: 'Switch to crisp light mode & add revenue cohorts',
    verifiedText: 'Verified across 6 routes · v3',
    chartLabel: 'REVENUE · 30D',
    chartDelta: '+18.2%',
    metrics: [
      { label: 'MRR', value: '$48.2k', delta: '+12.4%', positive: true },
      { label: 'COHORTS', value: '6', delta: '+2', positive: true },
      { label: 'CHURN', value: '1.8%', delta: '-0.3%', positive: true },
    ],
    linePath: 'M 4 58 C 28 52, 42 36, 68 39 C 96 42, 114 48, 138 30 C 160 14, 178 26, 200 18 C 214 13, 224 10, 236 6',
    areaPath: 'M 4 58 C 28 52, 42 36, 68 39 C 96 42, 114 48, 138 30 C 160 14, 178 26, 200 18 C 214 13, 224 10, 236 6 L 236 68 L 4 68 Z',
    beacon: { x: 186, y: 21 },
  },
  {
    slug: 'lumina-academy · live',
    version: 'v4',
    prompt: 'Add interactive quiz player & student leaderboard',
    verifiedText: 'Verified across 8 routes · v4',
    chartLabel: 'ENGAGEMENT · 30D',
    chartDelta: '+24.6%',
    metrics: [
      { label: 'LEARNERS', value: '12.4k', delta: '+19.1%', positive: true },
      { label: 'STREAK', value: '86%', delta: '+4.2%', positive: true },
      { label: 'COURSES', value: '24', delta: '+6', positive: true },
    ],
    linePath: 'M 4 54 C 30 48, 52 46, 78 32 C 102 20, 124 34, 152 24 C 176 16, 196 20, 236 9',
    areaPath: 'M 4 54 C 30 48, 52 46, 78 32 C 102 20, 124 34, 152 24 C 176 16, 196 20, 236 9 L 236 68 L 4 68 Z',
    beacon: { x: 152, y: 24 },
  },
  {
    slug: 'pulse-crm · live',
    version: 'v2',
    prompt: 'Build deal pipeline board with instant team sync',
    verifiedText: 'Verified across 5 routes · v2',
    chartLabel: 'VELOCITY · 30D',
    chartDelta: '+31.4%',
    metrics: [
      { label: 'PIPELINE', value: '$340k', delta: '+22.0%', positive: true },
      { label: 'WIN RATE', value: '38%', delta: '+5.4%', positive: true },
      { label: 'ACTIVE', value: '14', delta: '+3', positive: true },
    ],
    linePath: 'M 4 60 C 26 56, 48 44, 74 42 C 104 40, 120 22, 150 26 C 180 30, 204 14, 236 8',
    areaPath: 'M 4 60 C 26 56, 48 44, 74 42 C 104 40, 120 22, 150 26 C 180 30, 204 14, 236 8 L 236 68 L 4 68 Z',
    beacon: { x: 204, y: 15 },
  },
];

export default function LoginPage() {
  const supabase = createSupabaseBrowserClient();

  const [email, setEmail] = React.useState('');
  const [error, setError] = React.useState<string | null>(null);
  const [oauthLoading, setOauthLoading] = React.useState<'google' | 'github' | null>(null);
  const [emailLoading, setEmailLoading] = React.useState(false);
  const [magicLinkSentTo, setMagicLinkSentTo] = React.useState<string | null>(null);
  const [resendCooldown, setResendCooldown] = React.useState(0);
  const [nextPath, setNextPath] = React.useState<string>('/studio');
  const [activeSceneIdx, setActiveSceneIdx] = React.useState(0);
  const [isPreviewHovered, setIsPreviewHovered] = React.useState(false);
  const pageRef = React.useRef<HTMLDivElement>(null);

  // Read error & safe `next` redirect param (for collaborator invites like /invite/<token>)
  React.useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlError = params.get('error_description') || params.get('error');
    if (urlError) setError(urlError);
    const rawNext = params.get('next');
    if (rawNext && rawNext.startsWith('/') && !rawNext.startsWith('//')) {
      setNextPath(rawNext);
    }
  }, []);

  // Auto-cycle live preview showcase scenes (pauses cleanly when hovered)
  React.useEffect(() => {
    if (isPreviewHovered) return;
    const id = setInterval(() => {
      setActiveSceneIdx((prev) => (prev + 1) % PREVIEW_SCENES.length);
    }, 4800);
    return () => clearInterval(id);
  }, [isPreviewHovered]);

  // Resend magic link cooldown countdown
  React.useEffect(() => {
    if (resendCooldown <= 0) return;
    const id = setInterval(() => {
      setResendCooldown((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => clearInterval(id);
  }, [resendCooldown]);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const el = pageRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    el.style.setProperty('--mx', `${e.clientX - rect.left}px`);
    el.style.setProperty('--my', `${e.clientY - rect.top}px`);
  };

  const buildCallbackUrl = () => {
    const base = `${window.location.origin}/auth/callback`;
    return nextPath ? `${base}?next=${encodeURIComponent(nextPath)}` : base;
  };

  const handleOAuthLogin = async (provider: 'google' | 'github') => {
    setError(null);
    setOauthLoading(provider);
    try {
      const { error: authErr } = await supabase.auth.signInWithOAuth({
        provider,
        options: {
          redirectTo: buildCallbackUrl(),
        },
      });
      if (authErr) {
        setError(authErr.message);
        setOauthLoading(null);
      }
    } catch (err: any) {
      setError(err?.message || `Unable to sign in with ${provider}.`);
      setOauthLoading(null);
    }
  };

  const handleMagicLinkSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const cleaned = email.trim().toLowerCase();
    if (!cleaned || !cleaned.includes('@')) {
      setError('Please enter a valid work or personal email address.');
      return;
    }
    setError(null);
    setEmailLoading(true);
    try {
      const { error: otpErr } = await supabase.auth.signInWithOtp({
        email: cleaned,
        options: {
          emailRedirectTo: buildCallbackUrl(),
        },
      });
      if (otpErr) {
        setError(otpErr.message);
      } else {
        setMagicLinkSentTo(cleaned);
        setResendCooldown(30);
      }
    } catch (err: any) {
      setError(err?.message || 'Failed to send magic link. Please try again.');
    } finally {
      setEmailLoading(false);
    }
  };

  const scene = PREVIEW_SCENES[activeSceneIdx];
  const isInviteRedirect = nextPath.startsWith('/invite/');
  const isAnyBusy = Boolean(oauthLoading || emailLoading);

  return (
    <div
      ref={pageRef}
      onMouseMove={handleMouseMove}
      style={{ '--mx': '50%', '--my': '40%' } as React.CSSProperties}
      className="relative min-h-screen w-full bg-[#090B10] text-[#F8FAFC] overflow-hidden flex flex-col lg:flex-row"
    >
      {/* ── LAYER 1: Animated Tactile Midnight Studio Background ── */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden" aria-hidden="true">
        {/* Base 24px dotted drafting grid */}
        <div
          className="absolute inset-0 opacity-90"
          style={{
            backgroundImage: 'radial-gradient(circle, rgba(255, 255, 255, 0.075) 1px, transparent 1px)',
            backgroundSize: '24px 24px',
          }}
        />

        {/* Subtle interactive mouse spotlight */}
        <div
          className="absolute inset-0 transition-opacity duration-300"
          style={{
            background:
              'radial-gradient(560px circle at var(--mx) var(--my), rgba(79, 124, 246, 0.11), rgba(34, 211, 238, 0.04) 40%, transparent 72%)',
          }}
        />

        {/* Slow-drifting aurora ambient orbs */}
        <div className="animate-forge-orb-a absolute -top-28 -left-24 w-[520px] h-[520px] rounded-full bg-[#6055F6]/[0.14] blur-[120px]" />
        <div className="animate-forge-orb-b absolute bottom-[-140px] left-[22%] w-[540px] h-[540px] rounded-full bg-[#00C2FF]/[0.11] blur-[130px]" />
        <div className="animate-forge-orb-c absolute top-[18%] right-[-100px] w-[460px] h-[460px] rounded-full bg-[#8B5CF6]/[0.12] blur-[125px]" />

        {/* Animated light-trace beams gliding along drafting grid lines */}
        <div
          className="absolute top-[22%] left-0 h-px w-[34%] bg-gradient-to-r from-transparent via-cyan-400/55 to-transparent"
          style={{ animation: 'forgeBeamHorizontal 11s linear infinite' }}
        />
        <div
          className="absolute top-[68%] left-0 h-px w-[28%] bg-gradient-to-r from-transparent via-indigo-400/45 to-transparent"
          style={{ animation: 'forgeBeamHorizontal 14s linear 4.5s infinite' }}
        />
        <div
          className="absolute top-0 left-[26%] w-px h-[32%] bg-gradient-to-b from-transparent via-violet-400/45 to-transparent"
          style={{ animation: 'forgeBeamVertical 13s linear 2s infinite' }}
        />
        <div
          className="absolute top-0 right-[24%] w-px h-[28%] bg-gradient-to-b from-transparent via-cyan-400/40 to-transparent"
          style={{ animation: 'forgeBeamVertical 16s linear 6.5s infinite' }}
        />

        {/* Subtle vignette to anchor focus on content */}
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_45%,rgba(5,7,11,0.68)_100%)]" />
      </div>

      {/* ── LEFT PANEL (~52%): Animated Visual Studio Showcase ── */}
      <section className="relative z-10 w-full lg:w-[52%] flex flex-col justify-between px-6 sm:px-10 lg:px-14 xl:px-20 py-8 lg:py-11 lg:border-r lg:border-white/[0.06]">
        {/* Top-left brand lockup */}
        <div
          className="animate-forge-fade-up flex items-center gap-3"
          style={{ animationDelay: '0ms' }}
        >
          <ForgeLogo size={32} glow={true} animated={true} />
          <span className="font-heading font-bold text-lg text-white tracking-tight">
            ForgeUI
          </span>
          <span className="text-[10px] font-mono uppercase tracking-[0.14em] px-2.5 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-slate-400">
            AI UI Studio
          </span>
        </div>

        {/* Centerpiece editorial headline + animated floating studio preview */}
        <div className="my-10 lg:my-auto max-w-[560px]">
          <h1
            className="animate-forge-fade-up font-heading font-bold text-3xl sm:text-4xl xl:text-[42px] leading-[1.12] tracking-[-0.025em] text-[#F8FAFC]"
            style={{ animationDelay: '80ms' }}
          >
            Prompt, preview, and ship{' '}
            <span className="animate-forge-gradient bg-gradient-to-r from-[#8B5CF6] via-[#4F7CF6] to-[#22D3EE] bg-clip-text text-transparent">
              production UIs
            </span>{' '}
            together.
          </h1>

          <p
            className="animate-forge-fade-up mt-4 text-sm sm:text-[15px] leading-relaxed text-[#94A3B8] max-w-[490px]"
            style={{ animationDelay: '160ms' }}
          >
            Turn ideas into live multi-page prototypes with real-time visual auditing and multiplayer editing.
          </p>

          {/* Animated Floating Studio Preview Vignette */}
          <div
            className="animate-forge-fade-up mt-8 hidden sm:block"
            style={{ animationDelay: '240ms' }}
            onMouseEnter={() => setIsPreviewHovered(true)}
            onMouseLeave={() => setIsPreviewHovered(false)}
          >
            <div className="animate-forge-float relative rounded-2xl bg-gradient-to-b from-[#131826]/95 to-[#0B0E17]/95 border border-white/[0.09] shadow-[0_24px_60px_rgba(0,0,0,0.65),0_0_40px_rgba(79,124,246,0.12),inset_0_1px_0_rgba(255,255,255,0.12)] overflow-hidden transition-transform duration-500 hover:scale-[1.01]">
              {/* Top specular sheen */}
              <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-cyan-400/50 to-transparent" />

              {/* Window Chrome Bar */}
              <div className="px-4 py-2.5 border-b border-white/[0.06] flex items-center justify-between bg-[#0E121D]/90">
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-1.5">
                    <span className="size-2.5 rounded-full bg-[#FF5F56]/90" />
                    <span className="size-2.5 rounded-full bg-[#FFBD2E]/90" />
                    <span className="size-2.5 rounded-full bg-[#27C93F]/90" />
                  </div>
                  <div className="flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-white/[0.03] border border-white/[0.06]">
                    <span className="size-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    <span className="text-[11px] font-mono text-slate-300">
                      {scene.slug}
                    </span>
                  </div>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.08] text-slate-400">
                  {scene.version}
                </span>
              </div>

              {/* Split Mini Workspace Body */}
              <div className="p-4 grid grid-cols-12 gap-3.5">
                {/* Mini Left Prompt + Collaborators */}
                <div className="col-span-5 flex flex-col justify-between gap-3">
                  <div className="rounded-xl bg-[#0A0D14]/90 border border-white/[0.07] p-3.5 space-y-2.5 shadow-[inset_0_2px_6px_rgba(0,0,0,0.5)]">
                    <div className="flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider text-indigo-300">
                      <Sparkles size={11} className="text-cyan-400" />
                      <span>Prompt</span>
                    </div>
                    <p
                      key={`prompt-${activeSceneIdx}`}
                      className="text-[13px] leading-snug text-slate-100 font-medium animate-forge-fade-up"
                    >
                      {scene.prompt}
                    </p>
                    <div className="pt-1 flex items-center gap-1.5 text-[10px] font-mono text-emerald-400/90">
                      <span className="size-1.5 rounded-full bg-emerald-400 animate-pulse shrink-0" />
                      <span className="truncate">{scene.verifiedText}</span>
                    </div>
                  </div>

                  {/* Live Collaborator Pill */}
                  <div className="rounded-xl bg-[#0A0D14]/90 border border-white/[0.07] px-3 py-2 flex items-center justify-between">
                    <div className="flex items-center gap-2 min-w-0">
                      <div className="flex -space-x-1.5 shrink-0">
                        <span className="size-5 rounded-full bg-gradient-to-br from-indigo-500 to-cyan-400 ring-2 ring-[#0A0D14] flex items-center justify-center text-[9px] font-bold text-white">
                          A
                        </span>
                        <span className="size-5 rounded-full bg-gradient-to-br from-violet-500 to-sky-400 ring-2 ring-[#0A0D14] flex items-center justify-center text-[9px] font-bold text-white">
                          M
                        </span>
                      </div>
                      <span className="text-[11px] text-slate-300 font-medium truncate">
                        Alex, Maya
                      </span>
                    </div>
                    <span className="flex items-center gap-1 text-[10px] font-mono text-emerald-400 shrink-0">
                      <span className="size-1.5 rounded-full bg-emerald-400 animate-pulse" />
                      Live
                    </span>
                  </div>
                </div>

                {/* Mini Right Dashboard Canvas */}
                <div className="col-span-7 flex flex-col gap-3">
                  {/* 3 KPI Cards */}
                  <div className="grid grid-cols-3 gap-2">
                    {scene.metrics.map((m) => (
                      <div
                        key={`${activeSceneIdx}-${m.label}`}
                        className="animate-forge-fade-up rounded-xl bg-[#0A0D14]/90 border border-white/[0.07] p-2.5"
                      >
                        <div className="text-[9px] font-mono uppercase tracking-wider text-slate-500">
                          {m.label}
                        </div>
                        <div className="mt-1 text-sm font-heading font-bold text-white tracking-tight">
                          {m.value}
                        </div>
                        <div className="mt-0.5 text-[10px] font-mono text-emerald-400">
                          {m.delta}
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Animated Revenue Spline Chart */}
                  <div className="relative rounded-xl bg-[#0A0D14]/90 border border-white/[0.07] p-3 flex-1 overflow-hidden">
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-[9px] font-mono uppercase tracking-wider text-slate-400">
                        {scene.chartLabel}
                      </span>
                      <span className="text-[10px] font-mono text-cyan-300 font-medium">
                        {scene.chartDelta}
                      </span>
                    </div>

                    <svg
                      key={`chart-${activeSceneIdx}`}
                      viewBox="0 0 240 70"
                      className="w-full h-[64px] overflow-visible"
                      aria-hidden="true"
                    >
                      <defs>
                        <linearGradient id="loginSplineStroke" x1="0%" y1="0%" x2="100%" y2="0%">
                          <stop offset="0%" stopColor="#8B5CF6" />
                          <stop offset="50%" stopColor="#4F7CF6" />
                          <stop offset="100%" stopColor="#22D3EE" />
                        </linearGradient>
                        <linearGradient id="loginSplineFill" x1="0%" y1="0%" x2="0%" y2="100%">
                          <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.28" />
                          <stop offset="100%" stopColor="#6055F6" stopOpacity="0.0" />
                        </linearGradient>
                      </defs>

                      {/* Subtle gridlines */}
                      <line x1="0" y1="22" x2="240" y2="22" stroke="rgba(255,255,255,0.04)" strokeDasharray="3 3" />
                      <line x1="0" y1="46" x2="240" y2="46" stroke="rgba(255,255,255,0.04)" strokeDasharray="3 3" />

                      <path d={scene.areaPath} fill="url(#loginSplineFill)" />
                      <path
                        d={scene.linePath}
                        fill="none"
                        stroke="url(#loginSplineStroke)"
                        strokeWidth="2.4"
                        strokeLinecap="round"
                        strokeDasharray="320"
                        style={{ animation: 'forgeDrawLine 1.15s cubic-bezier(0.22, 1, 0.36, 1) forwards' }}
                      />

                      {/* Pulsing Live Beacon Dot */}
                      <circle cx={scene.beacon.x} cy={scene.beacon.y} r="7" fill="#22D3EE" opacity="0.22">
                        <animate attributeName="r" values="4;10;4" dur="2.2s" repeatCount="indefinite" />
                        <animate attributeName="opacity" values="0.35;0.05;0.35" dur="2.2s" repeatCount="indefinite" />
                      </circle>
                      <circle
                        cx={scene.beacon.x}
                        cy={scene.beacon.y}
                        r="3.2"
                        fill="#22D3EE"
                        stroke="#090B10"
                        strokeWidth="1.5"
                      />
                    </svg>

                    {/* Floating live collaborator cursor pill */}
                    <div className="animate-forge-cursor pointer-events-none absolute bottom-3 right-8 flex items-center gap-1">
                      <span className="inline-block size-2 rotate-45 rounded-[1px] bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)]" />
                      <span className="px-1.5 py-0.5 rounded-md bg-cyan-500/20 border border-cyan-400/35 text-[9px] font-mono text-cyan-200 backdrop-blur-sm">
                        Maya
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Interactive Scene Switcher Dots */}
              <div className="px-4 py-2 border-t border-white/[0.04] bg-[#0B0E17]/70 flex items-center justify-between">
                <span className="text-[10px] font-mono text-slate-500">
                  Real-time Vite + Visual Critic Loop
                </span>
                <div className="flex items-center gap-1.5">
                  {PREVIEW_SCENES.map((s, idx) => (
                    <button
                      key={s.slug}
                      type="button"
                      onClick={() => setActiveSceneIdx(idx)}
                      aria-label={`Preview scene ${idx + 1}`}
                      className={cn(
                        'h-1.5 rounded-full transition-all duration-300 cursor-pointer',
                        idx === activeSceneIdx
                          ? 'w-5 bg-gradient-to-r from-[#8B5CF6] to-[#22D3EE]'
                          : 'w-1.5 bg-white/15 hover:bg-white/35'
                      )}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Bottom-left subtle mono trust strip */}
        <div
          className="animate-forge-fade-up hidden lg:flex items-center gap-2.5 text-[11px] font-mono text-slate-500"
          style={{ animationDelay: '320ms' }}
        >
          <span>Live Vite Sandbox</span>
          <span className="text-slate-700">•</span>
          <span>Instant Version Restore</span>
          <span className="text-slate-700">•</span>
          <span>Multiplayer Ready</span>
        </div>
      </section>

      {/* ── RIGHT PANEL (~48%): Tactile Animated Auth Card ── */}
      <section className="relative z-10 w-full lg:w-[48%] flex-1 flex items-center justify-center px-5 sm:px-8 py-10 lg:py-12">
        <div
          className="animate-forge-fade-up relative w-full max-w-[420px]"
          style={{ animationDelay: '140ms' }}
        >
          {/* Ambient glow halo behind card */}
          <div className="pointer-events-none absolute -inset-1 rounded-[26px] bg-gradient-to-b from-indigo-500/20 via-cyan-500/10 to-transparent blur-xl opacity-60" />

          {/* Main Elevated Studio Card */}
          <div className="relative rounded-[22px] bg-gradient-to-b from-[#121723]/95 to-[#0C1018]/95 backdrop-blur-xl border border-white/[0.09] shadow-[0_24px_64px_rgba(0,0,0,0.65),inset_0_1px_0_rgba(255,255,255,0.14)] p-7 sm:p-8 overflow-hidden">
            {/* Subtle top edge cyan/indigo specular highlight */}
            <div className="pointer-events-none absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-indigo-400/60 to-transparent" />

            {/* Optional Invite Context Banner */}
            {isInviteRedirect && (
              <div className="mb-5 px-3.5 py-2 rounded-xl bg-cyan-500/10 border border-cyan-400/25 flex items-center gap-2 text-xs text-cyan-200">
                <Sparkles size={13} className="text-cyan-400 shrink-0" />
                <span>Sign in to accept your workspace invitation.</span>
              </div>
            )}

            {magicLinkSentTo ? (
              /* ── Magic Link Sent Confirmation State ── */
              <div className="animate-forge-fade-up py-4 text-center space-y-5">
                <div className="mx-auto size-14 rounded-2xl bg-emerald-500/10 border border-emerald-400/30 flex items-center justify-center shadow-[0_0_30px_rgba(16,185,129,0.2)]">
                  <CheckCircle2 size={28} className="text-emerald-400" />
                </div>

                <div className="space-y-2">
                  <h2 className="font-heading font-bold text-2xl text-white tracking-tight">
                    Check your inbox
                  </h2>
                  <p className="text-sm text-slate-400 leading-relaxed">
                    We sent a one-click sign-in link to{' '}
                    <span className="text-slate-100 font-medium">{magicLinkSentTo}</span>.
                  </p>
                </div>

                <div className="pt-2 space-y-2.5">
                  <button
                    type="button"
                    disabled={resendCooldown > 0 || emailLoading}
                    onClick={() => handleMagicLinkSubmit()}
                    className="w-full h-11 rounded-xl bg-gradient-to-b from-[#171D2C] to-[#111622] hover:from-[#1D2436] hover:to-[#151B2A] border border-white/[0.1] text-sm font-medium text-slate-200 hover:text-white flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {emailLoading ? (
                      <Loader2 size={15} className="animate-spin text-cyan-400" />
                    ) : (
                      <RotateCcw size={14} className="text-slate-400" />
                    )}
                    <span>
                      {resendCooldown > 0
                        ? `Resend link in ${resendCooldown}s`
                        : 'Resend magic link'}
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setMagicLinkSentTo(null);
                      setError(null);
                    }}
                    className="w-full py-2 text-xs font-medium text-slate-400 hover:text-slate-200 transition-colors cursor-pointer"
                  >
                    Use a different email
                  </button>
                </div>
              </div>
            ) : (
              /* ── Primary Sign-In Form ── */
              <div>
                {/* Logo & Heading */}
                <div className="mb-6">
                  <ForgeLogo size={36} glow={true} className="mb-4" />
                  <h2 className="font-heading font-bold text-2xl text-[#F8FAFC] tracking-tight">
                    Sign in to ForgeUI
                  </h2>
                  <p className="mt-1.5 text-sm text-[#94A3B8] leading-relaxed">
                    Continue with your workspace account or get a magic link.
                  </p>
                </div>

                {/* OAuth Buttons (Google + GitHub) */}
                <div className="space-y-2.5">
                  <button
                    type="button"
                    disabled={isAnyBusy}
                    onClick={() => handleOAuthLogin('google')}
                    className="group w-full h-11 px-4 rounded-xl bg-gradient-to-b from-[#171D2C] to-[#111622] hover:from-[#1C2336] hover:to-[#151B2A] border border-white/[0.09] hover:border-white/[0.18] shadow-[0_2px_8px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.08)] flex items-center justify-center gap-2.5 text-sm font-medium text-slate-100 transition-all duration-200 hover:-translate-y-[1px] active:translate-y-0 cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed"
                  >
                    {oauthLoading === 'google' ? (
                      <Loader2 size={17} className="animate-spin text-cyan-400" />
                    ) : (
                      <GoogleIcon size={18} />
                    )}
                    <span>
                      {oauthLoading === 'google' ? 'Redirecting to Google...' : 'Continue with Google'}
                    </span>
                  </button>

                  <button
                    type="button"
                    disabled={isAnyBusy}
                    onClick={() => handleOAuthLogin('github')}
                    className="group w-full h-11 px-4 rounded-xl bg-gradient-to-b from-[#171D2C] to-[#111622] hover:from-[#1C2336] hover:to-[#151B2A] border border-white/[0.09] hover:border-white/[0.18] shadow-[0_2px_8px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.08)] flex items-center justify-center gap-2.5 text-sm font-medium text-slate-100 transition-all duration-200 hover:-translate-y-[1px] active:translate-y-0 cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed"
                  >
                    {oauthLoading === 'github' ? (
                      <Loader2 size={17} className="animate-spin text-cyan-400" />
                    ) : (
                      <GithubIcon size={18} />
                    )}
                    <span>
                      {oauthLoading === 'github' ? 'Redirecting to GitHub...' : 'Continue with GitHub'}
                    </span>
                  </button>
                </div>

                {/* Divider */}
                <div className="my-6 flex items-center gap-3">
                  <div className="h-px flex-1 bg-white/[0.08]" />
                  <span className="text-[11px] font-medium text-slate-500">
                    or continue with email
                  </span>
                  <div className="h-px flex-1 bg-white/[0.08]" />
                </div>

                {/* Email Magic Link Form */}
                <form onSubmit={handleMagicLinkSubmit} className="space-y-3.5">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="login-email"
                      className="block text-xs font-medium text-slate-300"
                    >
                      Work or personal email
                    </label>
                    <div className="relative group">
                      <Mail
                        size={15}
                        className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500 group-focus-within:text-cyan-400 transition-colors"
                      />
                      <input
                        id="login-email"
                        type="email"
                        autoComplete="email"
                        required
                        disabled={isAnyBusy}
                        value={email}
                        onChange={(e) => {
                          setEmail(e.target.value);
                          if (error) setError(null);
                        }}
                        placeholder="you@company.com"
                        className="w-full h-11 pl-10 pr-4 rounded-xl bg-[#0A0D14] border border-white/[0.1] hover:border-white/[0.18] focus:border-indigo-400/80 focus:ring-2 focus:ring-indigo-500/25 shadow-[inset_0_2px_5px_rgba(0,0,0,0.6)] text-sm text-white placeholder:text-slate-500 outline-none transition-all disabled:opacity-55"
                      />
                    </div>
                  </div>

                  {/* Signature Gradient CTA with Hover Sheen */}
                  <button
                    type="submit"
                    disabled={isAnyBusy || !email.trim()}
                    className="group relative w-full h-11 rounded-xl bg-gradient-to-r from-[#6055F6] via-[#3B82F6] to-[#00C2FF] text-white text-sm font-semibold shadow-[0_8px_24px_rgba(59,130,246,0.32),inset_0_1px_0_rgba(255,255,255,0.28)] hover:shadow-[0_10px_28px_rgba(0,194,255,0.38),inset_0_1px_0_rgba(255,255,255,0.35)] hover:-translate-y-[1px] active:translate-y-0 transition-all duration-200 overflow-hidden flex items-center justify-center gap-2 cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed disabled:hover:translate-y-0"
                  >
                    <span
                      className="pointer-events-none absolute inset-y-0 w-1/3 bg-gradient-to-r from-transparent via-white/25 to-transparent opacity-0 group-hover:opacity-100"
                      style={{ animation: 'forgeSheen 1.2s ease-in-out infinite' }}
                    />
                    {emailLoading ? (
                      <>
                        <Loader2 size={16} className="animate-spin" />
                        <span>Sending magic link...</span>
                      </>
                    ) : (
                      <>
                        <span>Send magic link</span>
                        <ArrowRight
                          size={15}
                          className="transition-transform duration-200 group-hover:translate-x-0.5"
                        />
                      </>
                    )}
                  </button>

                  <p className="text-center text-xs text-slate-500 leading-relaxed pt-0.5">
                    No password needed — we&apos;ll email you a one-click sign-in link.
                  </p>
                </form>

                {/* Error Feedback */}
                {error && (
                  <div
                    role="alert"
                    className="mt-4 px-3.5 py-2.5 rounded-xl bg-red-500/10 border border-red-500/25 flex items-start gap-2 text-xs text-red-300"
                  >
                    <AlertCircle size={14} className="text-red-400 shrink-0 mt-0.5" />
                    <span className="leading-relaxed">{error}</span>
                  </div>
                )}

                {/* Legal Footer */}
                <p className="mt-7 pt-5 border-t border-white/[0.06] text-center text-[11px] text-slate-500 leading-relaxed">
                  By continuing, you agree to ForgeUI&apos;s{' '}
                  <span className="text-slate-400 underline underline-offset-2 decoration-white/20">
                    Terms of Service
                  </span>{' '}
                  and{' '}
                  <span className="text-slate-400 underline underline-offset-2 decoration-white/20">
                    Privacy Policy
                  </span>
                  .
                </p>
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
