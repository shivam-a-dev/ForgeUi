// components/chat/MarkdownMessage.tsx
'use client';

import * as React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Components } from 'react-markdown';
import { cn } from 'cn';

interface MarkdownMessageProps {
  text: string;
  className?: string;
}

const markdownComponents: Components = {
  h1: ({ children }) => (
    <h3 className="text-[15px] font-semibold text-white tracking-tight pt-1 first:pt-0">{children}</h3>
  ),
  h2: ({ children }) => (
    <h3 className="text-[15px] font-semibold text-white tracking-tight pt-1 first:pt-0">{children}</h3>
  ),
  h3: ({ children }) => (
    <h4 className="text-[13.5px] font-semibold text-white/95 tracking-tight pt-0.5 first:pt-0">{children}</h4>
  ),
  h4: ({ children }) => (
    <h5 className="text-[13px] font-semibold text-white/90 pt-0.5 first:pt-0">{children}</h5>
  ),
  p: ({ children }) => <p className="leading-relaxed">{children}</p>,
  ul: ({ children }) => (
    <ul className="space-y-1.5 pl-4 list-disc marker:text-cyan-400/75">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="space-y-1.5 pl-4 list-decimal marker:text-cyan-400/80 marker:font-medium">{children}</ol>
  ),
  li: ({ children }) => <li className="pl-0.5 leading-relaxed">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-white">{children}</strong>,
  em: ({ children }) => <em className="italic text-slate-100">{children}</em>,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-cyan-400/50 pl-3 py-0.5 text-slate-300/90 italic">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="border-white/[0.08] my-2" />,
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      onClick={(e) => e.stopPropagation()}
      className="text-cyan-300 hover:text-cyan-200 underline decoration-cyan-400/65 underline-offset-2 font-medium transition-colors break-all"
    >
      {children}
    </a>
  ),
  pre: ({ children }) => (
    <pre className="overflow-x-auto rounded-xl bg-black/50 border border-white/[0.08] p-3 text-xs font-mono text-cyan-100 leading-relaxed">
      {children}
    </pre>
  ),
  code: ({ className, children, ...props }) => {
    const isBlock = Boolean(className && className.includes('language-'));
    if (isBlock) {
      return (
        <code className={cn('font-mono text-xs text-cyan-100', className)} {...props}>
          {children}
        </code>
      );
    }
    return (
      <code
        className="px-1.5 py-0.5 mx-0.5 rounded-md bg-white/[0.08] border border-white/[0.1] text-cyan-200 font-mono text-[12px] align-baseline"
        {...props}
      >
        {children}
      </code>
    );
  },
  table: ({ children }) => (
    <div className="overflow-x-auto rounded-lg border border-white/[0.08]">
      <table className="w-full text-xs text-left border-collapse">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-white/[0.04] text-slate-200">{children}</thead>,
  th: ({ children }) => <th className="px-2.5 py-1.5 font-semibold border-b border-white/[0.08]">{children}</th>,
  td: ({ children }) => <td className="px-2.5 py-1.5 border-b border-white/[0.05] text-slate-300">{children}</td>,
};

export function MarkdownMessage({ text, className }: MarkdownMessageProps) {
  if (!text) return null;

  return (
    <div className={cn('space-y-2.5 text-sm text-slate-200 leading-relaxed font-normal break-words', className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
        {text}
      </ReactMarkdown>
    </div>
  );
}
