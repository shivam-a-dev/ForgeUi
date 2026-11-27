import { useState } from 'react';
import { useStreamGeneration } from '@/hooks/useStreamGeneration';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Send } from 'lucide-react';

export default function ChatPanel({ projectId }: { projectId: string }) {
  const [prompt, setPrompt] = useState('');
  const { events, isGenerating, streamGeneration } = useStreamGeneration(projectId);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || isGenerating) return;
    streamGeneration(prompt);
  };

  return (
    <div className="flex flex-col h-full border-r border-slate-800 bg-slate-900">
      {/* Chat History / Streaming Log */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {events.length === 0 && (
          <div className="text-slate-500 text-sm text-center mt-10">
            Describe the UI you want to build...
          </div>
        )}
        {events.map((event, i) => (
          <div key={i} className="bg-slate-800/50 rounded-lg p-3 border border-slate-700">
            <div className="flex items-center gap-2 text-xs font-bold text-indigo-400 uppercase mb-1">
              {event.node}
              {event.status && <span className="text-slate-500">({event.status})</span>}
            </div>
            <p className="text-sm text-slate-300">{event.message}</p>
          </div>
        ))}
        {isGenerating && (
          <div className="flex items-center gap-2 text-slate-500 text-sm animate-pulse">
            <div className="w-2 h-2 bg-indigo-500 rounded-full"></div>
            Agents are working...
          </div>
        )}
      </div>

      {/* Chat Input */}
      <form onSubmit={handleSubmit} className="p-4 border-t border-slate-800 flex gap-2">
        <Input
          type="text"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="e.g., Build a CRM dashboard for a SaaS app"
          className="flex-1 bg-slate-800 text-slate-100 border-slate-700 focus-visible:ring-indigo-500"
          disabled={isGenerating}
        />
        <Button
          type="submit"
          disabled={isGenerating || !prompt.trim()}
          size="icon"
          className="shrink-0 bg-indigo-600 hover:bg-indigo-700 text-white"
        >
          <Send size={18} />
        </Button>
      </form>
    </div>
  );
}