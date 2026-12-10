// components/chat/LinkifiedText.tsx
'use client';

import * as React from 'react';
import { ExternalLink } from 'lucide-react';
import { cn } from 'cn';

export interface TextSegment {
  type: 'text' | 'url';
  value: string;
  href?: string;
}

const URL_TOKEN_REGEX = /(https?:\/\/[^\s<>()]+|www\.[^\s<>()]+)/gi;
const TRAILING_PUNCT_REGEX = /[.,;:!?'"`)\]}]+$/;

export function normalizeUrlHref(raw: string): string {
  return /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
}

export function formatUrlHostLabel(raw: string): string {
  try {
    const parsed = new URL(normalizeUrlHref(raw));
    const host = parsed.hostname.replace(/^www\./i, '');
    const path = parsed.pathname && parsed.pathname !== '/' ? parsed.pathname : '';
    const combined = `${host}${path}`;
    return combined.length > 36 ? `${combined.slice(0, 35)}…` : combined;
  } catch {
    return raw.length > 36 ? `${raw.slice(0, 35)}…` : raw;
  }
}

export function splitTextWithUrls(text: string): TextSegment[] {
  if (!text) return [];
  const segments: TextSegment[] = [];
  let lastIndex = 0;

  URL_TOKEN_REGEX.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = URL_TOKEN_REGEX.exec(text)) !== null) {
    const start = match.index;
    const rawMatch = match[0];

    if (start > lastIndex) {
      segments.push({ type: 'text', value: text.slice(lastIndex, start) });
    }

    // Trim trailing sentence punctuation (e.g. "https://www.outcrowd.io/." -> "https://www.outcrowd.io/")
    const trimmedUrl = rawMatch.replace(TRAILING_PUNCT_REGEX, '');
    const trailing = rawMatch.slice(trimmedUrl.length);

    if (trimmedUrl.length >= 4 && trimmedUrl.includes('.')) {
      segments.push({
        type: 'url',
        value: trimmedUrl,
        href: normalizeUrlHref(trimmedUrl),
      });
      if (trailing) {
        segments.push({ type: 'text', value: trailing });
      }
    } else {
      segments.push({ type: 'text', value: rawMatch });
    }

    lastIndex = start + rawMatch.length;
  }

  if (lastIndex < text.length) {
    segments.push({ type: 'text', value: text.slice(lastIndex) });
  }

  return segments;
}

export function extractUniqueUrls(text: string): Array<{ raw: string; href: string; label: string }> {
  const seen = new Set<string>();
  const results: Array<{ raw: string; href: string; label: string }> = [];
  for (const seg of splitTextWithUrls(text)) {
    if (seg.type === 'url' && seg.href && !seen.has(seg.href)) {
      seen.add(seg.href);
      results.push({
        raw: seg.value,
        href: seg.href,
        label: formatUrlHostLabel(seg.value),
      });
    }
  }
  return results;
}

interface LinkifiedTextProps {
  text: string;
  variant?: 'user' | 'assistant' | 'reverted';
  className?: string;
}

export function LinkifiedText({ text, variant = 'assistant', className }: LinkifiedTextProps) {
  const segments = React.useMemo(() => splitTextWithUrls(text), [text]);

  if (!text) return null;

  const linkClass =
    variant === 'user'
      ? 'inline-flex items-center gap-1 underline decoration-white/85 underline-offset-2 font-medium text-white bg-white/15 hover:bg-white/25 rounded-md px-1.5 py-0.5 mx-0.5 transition-colors break-all align-baseline'
      : variant === 'reverted'
      ? 'text-cyan-400/80 hover:text-cyan-300 underline decoration-cyan-400/45 underline-offset-2 transition-colors break-all'
      : 'text-cyan-300 hover:text-cyan-200 underline decoration-cyan-400/65 underline-offset-2 font-medium transition-colors break-all';

  return (
    <span className={cn(className)}>
      {segments.map((seg, idx) =>
        seg.type === 'url' && seg.href ? (
          <a
            key={`${seg.href}-${idx}`}
            href={seg.href}
            target="_blank"
            rel="noopener noreferrer"
            onClick={(e) => e.stopPropagation()}
            className={linkClass}
          >
            <span>{seg.value}</span>
            {variant === 'user' && <ExternalLink size={11} className="shrink-0 opacity-90" />}
          </a>
        ) : (
          <React.Fragment key={idx}>{seg.value}</React.Fragment>
        )
      )}
    </span>
  );
}
