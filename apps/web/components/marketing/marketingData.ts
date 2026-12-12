import type * as React from 'react';
import {
  Code2,
  Download,
  FileCode,
  FileUp,
  FolderArchive,
  GitBranch,
  Globe,
  History,
  Image as ImageIcon,
  Lock,
  MessageSquarePlus,
  Mic,
  Palette,
  Plug,
  ScanEye,
  Sparkles,
  Users,
} from 'lucide-react';

export type PreviewTab = 'overview' | 'cohorts' | 'billing';

export interface HeroTabSpec {
  route: string;
  heading: string;
  metrics: { label: string; value: string; delta: string }[];
  line: string;
  area: string;
}

export const HERO_TABS: PreviewTab[] = ['overview', 'cohorts', 'billing'];

export const HERO_TAB_DATA: Record<PreviewTab, HeroTabSpec> = {
  overview: {
    route: '/dashboard',
    heading: 'Revenue Overview',
    metrics: [
      { label: 'MRR', value: '$84.6k', delta: '+18.4%' },
      { label: 'ACTIVE SEATS', value: '2,418', delta: '+9.2%' },
      { label: 'NET RETENTION', value: '114%', delta: '+3.1%' },
    ],
    line: 'M 4 64 C 34 58, 56 40, 92 44 C 128 48, 152 24, 194 28 C 232 32, 260 12, 316 8',
    area: 'M 4 64 C 34 58, 56 40, 92 44 C 128 48, 152 24, 194 28 C 232 32, 260 12, 316 8 L 316 74 L 4 74 Z',
  },
  cohorts: {
    route: '/cohorts',
    heading: 'Retention Cohorts',
    metrics: [
      { label: 'WEEK 4', value: '82.1%', delta: '+4.6%' },
      { label: 'WEEK 8', value: '74.8%', delta: '+6.1%' },
      { label: 'CHURN', value: '1.4%', delta: '-0.5%' },
    ],
    line: 'M 4 56 C 42 52, 74 36, 114 32 C 156 28, 190 34, 232 20 C 268 10, 292 14, 316 6',
    area: 'M 4 56 C 42 52, 74 36, 114 32 C 156 28, 190 34, 232 20 C 268 10, 292 14, 316 6 L 316 74 L 4 74 Z',
  },
  billing: {
    route: '/billing',
    heading: 'Usage & Plans',
    metrics: [
      { label: 'PRO PLANS', value: '612', delta: '+14.0%' },
      { label: 'ARPU', value: '$138', delta: '+7.8%' },
      { label: 'UPGRADES', value: '47', delta: '+21%' },
    ],
    line: 'M 4 66 C 40 60, 72 54, 116 42 C 160 30, 196 36, 238 18 C 272 8, 294 12, 316 5',
    area: 'M 4 66 C 40 60, 72 54, 116 42 C 160 30, 196 36, 238 18 C 272 8, 294 12, 316 5 L 316 74 L 4 74 Z',
  },
};

export const FLOATING_CHIPS = [
  { label: 'Playwright QA · Pass', pos: 'left-[4%] top-[54%]', speed: -340, tone: 'text-emerald-300 border-emerald-400/30 bg-emerald-500/10' },
  { label: 'Vite Build · 482ms', pos: 'right-[5%] top-[52%]', speed: -410, tone: 'text-cyan-300 border-cyan-400/30 bg-cyan-500/10' },
  { label: 'WCAG AA · 7.4:1', pos: 'left-[7%] top-[72%]', speed: -490, tone: 'text-indigo-300 border-indigo-400/30 bg-indigo-500/10' },
  { label: 'v3 Restore · $0', pos: 'right-[7%] top-[70%]', speed: -450, tone: 'text-violet-300 border-violet-400/30 bg-violet-500/10' },
  { label: 'LangGraph 4-Stage', pos: 'left-[13%] top-[36%]', speed: -370, tone: 'text-blue-300 border-blue-400/30 bg-blue-500/10' },
  { label: 'Seamless Theme Engine', pos: 'right-[12%] top-[35%]', speed: -530, tone: 'text-cyan-200 border-cyan-400/25 bg-white/[0.04]' },
] as const;

export const HERO_PIPELINE_CHECKS = [
  { label: 'Architecture & 3 Routes', meta: '1.1s' },
  { label: 'Multi-File React Codegen', meta: '9 files' },
  { label: 'Vite Production Bundle', meta: '482ms' },
  { label: 'Playwright Visual QA', meta: '0 issues' },
] as const;

export const ORBIT_STAGES = [
  {
    num: '01',
    kicker: 'PLAN & CLARIFY',
    title: 'Lock architecture before writing code.',
    body: 'Plan Mode surfaces one-click clarifying questions, maps every route, and establishes WCAG-safe color tokens before code generation starts.',
  },
  {
    num: '02',
    kicker: 'REACT BUILDER AGENT',
    title: 'Tool-calling React + Tailwind engineering.',
    body: 'An autonomous ReAct Builder Agent writes modular components, applies surgical diffs via grep_search & edit_file, and resumes cleanly from durable stage cursors.',
  },
  {
    num: '03',
    kicker: 'LIVE VITE BUNDLE',
    title: 'Real Vite preview with zero CDN drift.',
    body: 'Compiles your app into a cached Vite production bundle in under 500ms, synced with non-destructive v1 → v2 → v3 instant restore at $0 cost.',
  },
  {
    num: '04',
    kicker: 'PLAYWRIGHT VISUAL QA',
    title: 'Headless Chromium audits every route.',
    body: 'Verifies desktop & mobile viewports, WCAG contrast, broken assets, and scoped edited pages — routing defects surgically back into the builder agent.',
  },
] as const;

export const ORBIT_PLAN_OPTIONS = ['Sidebar + KPI Grid ✓', 'Top Nav + Split', 'Compact Dense'] as const;
export const ORBIT_PLAN_ROUTES = ['/overview', '/cohorts', '/billing'] as const;

export const ORBIT_FILE_ROWS = [
  { file: 'src/index.css', note: 'Semantic tokens', color: 'text-cyan-300' },
  { file: 'src/components/Shell.tsx', note: 'Layout + nav', color: 'text-indigo-300' },
  { file: 'src/pages/Dashboard.tsx', note: 'Charts & KPIs', color: 'text-blue-300' },
  { file: 'src/pages/Cohorts.tsx', note: 'Filterable grid', color: 'text-violet-300' },
  { file: 'src/App.tsx', note: 'Route tree', color: 'text-emerald-300' },
] as const;

export const ORBIT_QA_CHECKS = [
  { label: 'WCAG Pixel Contrast Audit', score: '7.4:1 avg' },
  { label: 'Desktop 1440px & Mobile 390px', score: '0px overflow' },
  { label: 'Broken Images & SVGs', score: '0 defects' },
  { label: 'Light / Dark Border Calibration', score: 'Calibrated' },
] as const;

export const FANNING_STATS = [
  {
    side: 'left' as const,
    offsetClass: '',
    stat: '4-Stage',
    label: 'Autonomous LangGraph Engine',
    detail: 'Plan, bespoke visual assets, multi-file codegen, real Vite compilation, and Playwright QA orchestrated in one closed loop.',
    accent: 'from-indigo-500/25 via-blue-500/10 to-transparent',
    statColor: 'from-[#A5B4FC] via-[#60A5FA] to-[#22D3EE]',
  },
  {
    side: 'right' as const,
    offsetClass: 'md:mt-20',
    stat: '100%',
    label: 'ReAct Agent + Compiler Gate',
    detail: 'Every build & surgical follow-up runs real tsc + Vite compilation with durable stage-cursor resume before Chromium renders.',
    accent: 'from-cyan-500/25 via-blue-500/10 to-transparent',
    statColor: 'from-[#22D3EE] via-[#60A5FA] to-[#818CF8]',
  },
  {
    side: 'left' as const,
    offsetClass: '',
    stat: '$0',
    label: 'Instant Non-Destructive Restore',
    detail: 'Preview any earlier version, undo latest edits, or edit-and-resend prompts cleanly without re-spending tokens.',
    accent: 'from-violet-500/25 via-indigo-500/10 to-transparent',
    statColor: 'from-[#C4B5FD] via-[#818CF8] to-[#38BDF8]',
  },
  {
    side: 'right' as const,
    offsetClass: 'md:mt-20',
    stat: '0',
    label: 'Broken Images or Motion Failures',
    detail: 'Parallel AI imagery, bespoke SVG marks, GSAP scroll-stage sweeps, and WCAG contrast checks verify every screen before handoff.',
    accent: 'from-emerald-500/20 via-cyan-500/10 to-transparent',
    statColor: 'from-[#6EE7B7] via-[#22D3EE] to-[#60A5FA]',
  },
] as const;

export type ExportFormat = 'zip' | 'html' | 'github';

export const EXPORT_FORMATS: Record<
  ExportFormat,
  {
    label: string;
    ext: string;
    desc: string;
    icon: React.ComponentType<{ className?: string }>;
  }
> = {
  zip: {
    label: 'Whole Project',
    ext: 'forgeui-app.zip',
    desc: 'Complete runnable Vite + React + TypeScript + Tailwind repository with package.json.',
    icon: FolderArchive,
  },
  html: {
    label: 'Standalone HTML',
    ext: 'index.html',
    desc: 'Single self-contained, zero-dependency HTML bundle ready to open or drop anywhere.',
    icon: FileCode,
  },
  github: {
    label: 'GitHub Push',
    ext: 'repo.git',
    desc: 'Create a private or public repository and push your generated codebase straight to GitHub.',
    icon: GitBranch,
  },
};

export interface BentoIconTile {
  icon: React.ComponentType<{ className?: string }>;
  tone: string;
}

export interface BentoCardSpec {
  id: string;
  icons: BentoIconTile[];
  badge?: { label: string; tone: string };
  title: string;
  description: string;
  staggered?: boolean;
  spanFull?: boolean;
  spotlightPrimary?: string;
  spotlightSecondary?: string;
  tags?: { label: string; tone?: string }[];
  checks?: { label: string; value: string; tone?: string }[];
  interactiveKind?: 'theme' | 'versions' | 'presence' | 'export' | 'github';
}

export const BENTO_CARDS: BentoCardSpec[] = [
  {
    id: 'react-builder',
    icons: [{ icon: Code2, tone: 'bg-indigo-500/15 border-indigo-400/25 text-indigo-300' }],
    badge: { label: 'Live', tone: 'bg-emerald-500/10 border-emerald-400/25 text-emerald-300' },
    title: 'Autonomous ReAct Builder & Vite Gate',
    description:
      'Writes modular TypeScript & Tailwind apps with surgical `edit_file` diffs, live `tsc --noEmit` + Vite bundling, and durable stage-cursor resume if a turn stops mid-build.',
    spotlightPrimary: 'rgba(34,211,238,0.35)',
    spotlightSecondary: 'rgba(99,102,241,0.12)',
    tags: [
      { label: 'ReAct Tools', tone: 'text-cyan-300' },
      { label: 'tsc + Vite', tone: 'text-cyan-300' },
      { label: 'Stage Resume', tone: 'text-cyan-300' },
    ],
  },
  {
    id: 'visual-qa',
    staggered: true,
    icons: [{ icon: ScanEye, tone: 'bg-cyan-500/15 border-cyan-400/25 text-cyan-300' }],
    badge: { label: 'Auto-Repair', tone: 'bg-cyan-500/10 border-cyan-400/25 text-cyan-300' },
    title: 'Playwright Visual QA Critic',
    description:
      'Renders desktop & mobile routes in headless Chromium—automatically navigating to edited sub-pages—to catch WCAG contrast defects, broken assets, and mobile overflow before looping back surgically.',
    spotlightPrimary: 'rgba(99,102,241,0.35)',
    spotlightSecondary: 'rgba(34,211,238,0.11)',
    checks: [
      { label: '✓ Pixel Contrast Audit', value: '7.4:1', tone: 'text-emerald-300' },
      { label: '✓ Mobile 390px Overflow', value: '0px', tone: 'text-emerald-300' },
    ],
  },
  {
    id: 'theme-engine',
    icons: [{ icon: Palette, tone: 'bg-violet-500/15 border-violet-400/25 text-violet-300' }],
    title: 'Seamless Theme Engine',
    description:
      'Swap full apps between crisp light and dark palettes with 2-step frozen CSS calibration and zero leftover dark/light residue.',
    spotlightPrimary: 'rgba(167,139,250,0.35)',
    interactiveKind: 'theme',
  },
  {
    id: 'version-history',
    staggered: true,
    icons: [{ icon: History, tone: 'bg-blue-500/15 border-blue-400/25 text-blue-300' }],
    badge: { label: '$0 Restore', tone: 'bg-white/[0.05] border-white/[0.1] text-cyan-300 normal-case' },
    title: 'Version History, Undo & Edit-Resend',
    description:
      'Preview any past turn, restore older versions instantaneously at zero LLM cost, or edit and resend earlier prompts while reverted history stays 1-click restorable.',
    spotlightPrimary: 'rgba(34,211,238,0.35)',
    interactiveKind: 'versions',
  },
  {
    id: 'plan-voice',
    icons: [{ icon: Mic, tone: 'bg-cyan-500/15 border-cyan-400/25 text-cyan-300' }],
    title: 'Plan / Build Modes & Voice Input',
    description:
      'Use guided Plan Mode for interactive clarifying questions before generation, switch to instant Build Mode anytime, or dictate prompts hands-free with Whisper transcription.',
  },
  {
    id: 'docs-auth',
    staggered: true,
    icons: [
      { icon: FileUp, tone: 'bg-indigo-500/15 border-indigo-400/25 text-indigo-300' },
      { icon: Lock, tone: 'bg-violet-500/15 border-violet-400/25 text-violet-300' },
    ],
    title: 'Docs, Images & Private Workspaces',
    description:
      "Upload PRDs, PDFs, and UI reference screenshots into organized collections — with passwordless Magic Link, Google, and GitHub sign-in keeping every user's workspace strictly isolated.",
  },
  {
    id: 'visual-assets',
    icons: [{ icon: ImageIcon, tone: 'bg-amber-500/15 border-amber-400/25 text-amber-300' }],
    badge: { label: 'Auto-Hosted', tone: 'bg-amber-500/10 border-amber-400/25 text-amber-300' },
    title: 'AI Visual Assets & Bespoke SVG Marks',
    description:
      'Crafts brand-driven SVG logos directly from your brand name, summary, and palette — alongside Nano Banana 2 editorial photography and 4 studio portrait avatars on permanent CDN with zero broken images.',
    spotlightPrimary: 'rgba(249,115,22,0.32)',
    tags: [
      { label: 'Bespoke SVG', tone: 'text-amber-200' },
      { label: 'Editorial AI', tone: 'text-amber-200' },
      { label: '4× Avatars', tone: 'text-amber-200' },
    ],
  },
  {
    id: 'scroll-choreography',
    staggered: true,
    icons: [{ icon: Sparkles, tone: 'bg-emerald-500/15 border-emerald-400/25 text-emerald-300' }],
    badge: { label: 'GSAP + Lenis', tone: 'bg-emerald-500/10 border-emerald-400/25 text-emerald-300' },
    title: 'Interactive Browser & Scroll Choreography',
    description:
      'Paste any public URL and the agent drives Chromium via interactive `scroll`, `click`, and `eval_js` actions to extract live tokens & MotionIR—compiled into GSAP ScrollTrigger + Lenis primitives.',
    spotlightPrimary: 'rgba(16,185,129,0.32)',
    checks: [
      { label: '✓ MotionIR Stage Sweep', value: '0% → 50% → 100%', tone: 'text-emerald-300' },
      { label: '✓ Smooth Scroll Runtime', value: 'Lenis + GSAP', tone: 'text-cyan-300' },
    ],
  },
  {
    id: 'realtime-collab',
    icons: [{ icon: Users, tone: 'bg-violet-500/15 border-violet-400/25 text-violet-300' }],
    badge: { label: 'Realtime Presence', tone: 'bg-emerald-500/10 border-emerald-400/25 text-emerald-300' },
    title: 'Collaborators & Public Share Links',
    description:
      'Invite teammates with Owner, Editor, and Viewer roles, see live Supabase Realtime presence avatars in the toolbar, and share read-only preview links in one click.',
    spotlightPrimary: 'rgba(139,92,246,0.34)',
    interactiveKind: 'presence',
  },
  {
    id: 'live-export',
    staggered: true,
    icons: [{ icon: Download, tone: 'bg-cyan-500/15 border-cyan-400/25 text-cyan-300' }],
    badge: { label: 'Live Export', tone: 'bg-emerald-500/10 border-emerald-400/25 text-emerald-300' },
    title: 'Export: Runnable ZIP & Standalone HTML',
    description:
      'Download a full Vite + React + TypeScript + Tailwind repository archive or a self-contained single-file HTML bundle with all CSS & JS inlined.',
    spotlightPrimary: 'rgba(34,211,238,0.34)',
    interactiveKind: 'export',
  },
  {
    id: 'github-sync',
    spanFull: true,
    icons: [{ icon: GitBranch, tone: 'bg-indigo-500/15 border-indigo-400/25 text-indigo-300' }],
    badge: { label: 'Live · GitHub Sync', tone: 'bg-emerald-500/10 border-emerald-400/25 text-emerald-300' },
    title: 'Full GitHub Sync & Atomic Commits',
    description:
      'Connect your GitHub account via OAuth popup right from the Share menu, create Private or Public repositories (or link existing ones), inspect exact SHA-1 changed-file diffs, and push atomic commits straight to `main`.',
    spotlightPrimary: 'rgba(99,102,241,0.34)',
    interactiveKind: 'github',
  },
];

export const VERSION_DEMO_CAPTIONS: Record<1 | 2 | 3, string> = {
  1: 'v1 — Initial multi-route layout & scaffold',
  2: 'v2 — Added revenue cohorts & filters',
  3: 'v3 — Light/dark switch + Playwright QA pass',
};

export const PRESENCE_AVATARS = [
  { initial: 'S', gradient: 'from-indigo-500 to-blue-500' },
  { initial: 'M', gradient: 'from-cyan-400 to-teal-500' },
  { initial: 'A', gradient: 'from-violet-500 to-fuchsia-500' },
] as const;

export const ROADMAP_ITEMS = [
  {
    id: 'mcp',
    icon: Plug,
    iconTone: 'bg-indigo-500/15 border-indigo-400/30 text-indigo-300',
    badgeTone: 'text-indigo-300',
    title: 'MCP Integration',
    description:
      'Connect Model Context Protocol servers to bring live design systems, schemas, and internal tools directly into ForgeUI generation.',
    footerText: 'mcp://design-tokens · ready',
    footerType: 'mono' as const,
    footerTone: 'text-indigo-300',
  },
  {
    id: 'comment-ui',
    icon: MessageSquarePlus,
    iconTone: 'bg-cyan-500/15 border-cyan-400/30 text-cyan-300',
    badgeTone: 'text-cyan-300',
    title: 'Comment on UI',
    description:
      'Pin threaded feedback directly onto any component or pixel in the live preview — and turn comments into instant visual edits.',
    footerText: '“Shift this KPI card to cyan”',
    footerType: 'comment' as const,
    footerTone: 'text-neutral-300',
  },
  {
    id: 'custom-deploy',
    icon: Globe,
    iconTone: 'bg-emerald-500/15 border-emerald-400/30 text-emerald-300',
    badgeTone: 'text-emerald-300',
    title: 'One-Click Custom Deploy',
    description:
      'Deploy any verified prototype to a custom subdomain with edge caching straight from the preview toolbar.',
    footerText: 'https://atlas.forgeui.app',
    footerType: 'mono' as const,
    footerTone: 'text-emerald-300 truncate',
  },
] as const;

export const FOOTER_ANCHOR_LINKS = [
  { href: '#features', label: 'Live Features' },
  { href: '#pipeline', label: 'Pipeline' },
  { href: '#upcoming', label: 'Upcoming' },
] as const;
