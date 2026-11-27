import { ForgeLogo } from '@/components/ui/forge-logo';
import ChatInput from '@/components/chat/ChatInput';

interface SuggestionCard {
  icon: string;
  title: string;
  description: string;
  prompt: string;
}

const SUGGESTIONS: SuggestionCard[] = [
  {
    icon: '📊',
    title: 'SaaS Analytics Dashboard',
    description: 'Metric KPI cards, revenue trends & filterable tables',
    prompt: 'Create a modern SaaS analytics dashboard with interactive metric cards, revenue trends, and filterable data tables.',
  },
  {
    icon: '🎓',
    title: 'LMS Learning Platform',
    description: 'Interactive course modules, video progress & quizzes',
    prompt: 'Build a modern Learning Management System (LMS) with interactive course modules, video progress tracking, and student quiz dashboard.',
  },
  {
    icon: '📋',
    title: 'Kanban Project Workspace',
    description: 'Drag-and-drop task cards, sprint filters & activity feed',
    prompt: 'Design a collaborative Kanban project management board with drag-and-drop task cards, sprint filters, and team activity timeline.',
  },
  {
    icon: '🛍️',
    title: 'E-Commerce Storefront',
    description: 'Product catalog grid, interactive slide-out cart & checkout',
    prompt: 'Build a modern e-commerce storefront with product grid filters, interactive cart drawer, and sleek checkout flow.',
  },
];

interface NewProjectHeroProps {
  projectId: string;
  onSend: (prompt: string, attachedFiles: string[], mode: "plan" | "build") => void;
  onStop?: () => void;
  isGenerating?: boolean;
  disabled?: boolean;
  onFilesUploaded?: (filename: string) => void;
  mode: "plan" | "build";
  onModeChange: (mode: "plan" | "build") => void;
  attachedFiles: string[];
  onAttachedFilesChange: (files: string[]) => void;
}

export function NewProjectHero({
  projectId,
  onSend,
  onStop,
  isGenerating = false,
  disabled = false,
  onFilesUploaded,
  mode,
  onModeChange,
  attachedFiles,
  onAttachedFilesChange,
}: NewProjectHeroProps) {
  const handleSelectCard = (prompt: string) => {
    onSend(prompt, attachedFiles, mode);
  };

  return (
    <div className="relative z-10 w-full flex-1 flex flex-col items-center justify-center px-4 py-8 max-w-3xl mx-auto select-none">
      {/* 1. Brand Logo */}
      <div className="mb-4">
        <ForgeLogo size={56} glow={true} animated={false} />
      </div>

      {/* 2. Heading */}
      <h1 className="text-3xl sm:text-4xl md:text-5xl font-heading font-bold text-white tracking-tight text-center mb-2.5">
        What&apos;s on your mind?
      </h1>

      {/* 3. High-Visibility Subtitle */}
      <p className="text-sm sm:text-base text-neutral-200 font-medium text-center max-w-lg leading-relaxed mb-6 drop-shadow-sm">
        Describe a screen, a flow, or a whole product. Forge UI builds it.
      </p>

      {/* 4. Center ChatInput Box with Matching Gradient Hover Shadow and Border */}
      <div className="w-full max-w-2xl">
        <ChatInput
          projectId={projectId}
          onSend={onSend}
          onStop={onStop}
          isGenerating={isGenerating}
          mode={mode}
          onModeChange={onModeChange}
          disabled={disabled || isGenerating}
          onFilesUploaded={onFilesUploaded}
          attachedFiles={attachedFiles}
          onAttachedFilesChange={onAttachedFilesChange}
          className="p-0 w-full"
          formClassName="bg-gradient-to-b from-[#111624] to-[#0D111A] hover:from-[#161D2E] hover:to-[#101522] border border-white/[0.09] hover:border-cyan-500/40 focus-within:border-cyan-500/40 shadow-[0_4px_14px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.08)] hover:shadow-[0_0_20px_rgba(96,85,246,0.25),0_0_35px_rgba(0,194,255,0.14)] focus-within:shadow-[0_0_20px_rgba(96,85,246,0.25),0_0_35px_rgba(0,194,255,0.14)] transition-all duration-200"
        />
      </div>

      {/* 5. Compact 2-per-row Suggestion Cards with Gradient Box Shadow on Hover */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-2xl mt-4">
        {SUGGESTIONS.map((card, idx) => (
          <button
            key={idx}
            type="button"
            onClick={() => handleSelectCard(card.prompt)}
            className="group relative flex flex-col justify-between p-3 rounded-xl bg-gradient-to-b from-[#111624] to-[#0D111A] hover:from-[#161D2E] hover:to-[#101522] border border-white/[0.09] hover:border-cyan-500/40 text-left transition-all duration-200 cursor-pointer shadow-[0_4px_14px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.08)] hover:shadow-[0_0_20px_rgba(96,85,246,0.25),0_0_35px_rgba(0,194,255,0.14)] active:scale-[0.99]"
          >
            {/* Top row: Icon + Try ↗ action badge */}
            <div className="flex items-center justify-between w-full mb-1.5">
              <div className="flex items-center gap-2">
                <span className="text-base">{card.icon}</span>
                <span className="text-xs sm:text-[13px] font-semibold text-white tracking-tight group-hover:text-cyan-300 transition-colors">
                  {card.title}
                </span>
              </div>
              <span className="text-cyan-400 text-[11px] font-mono font-medium opacity-80 group-hover:opacity-100 group-hover:translate-x-0.5 transition-all shrink-0">
                Try ↗
              </span>
            </div>

            {/* Bottom description line */}
            <p className="text-[11px] text-neutral-300/80 line-clamp-1 pl-6">
              {card.description}
            </p>
          </button>
        ))}
      </div>
    </div>
  );
}
