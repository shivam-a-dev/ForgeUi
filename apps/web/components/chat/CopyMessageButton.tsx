'use client';

import * as React from 'react';
import { CheckCircle2, Copy } from 'lucide-react';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from 'cn';

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatInlineMarkdown(line: string): string {
  // Preserve leading indentation spaces
  const leadingMatch = line.match(/^( +)/);
  const leading = leadingMatch ? '&nbsp;'.repeat(leadingMatch[1].length) : '';
  let rest = escapeHtml(leadingMatch ? line.slice(leadingMatch[1].length) : line);

  // Inline code spans first so markers inside backticks aren't styled
  const codeSpans: string[] = [];
  rest = rest.replace(/`([^`]+)`/g, (_, code) => {
    const idx = codeSpans.length;
    codeSpans.push(`<code>${code}</code>`);
    return `__FORGE_CODE_${idx}__`;
  });

  // Markdown links [label](https://...)
  rest = rest.replace(
    /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
    '<a href="$2">$1</a>'
  );
  // Bold (**text** or __text__)
  rest = rest.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  rest = rest.replace(/__([^_]+)__/g, '<strong>$1</strong>');
  // Italic (*text*)
  rest = rest.replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,!?:;]|$)/g, '$1<em>$2</em>');

  // Restore inline code spans
  rest = rest.replace(/__FORGE_CODE_(\d+)__/g, (_, idx) => codeSpans[Number(idx)] || '');
  return leading + rest;
}

/**
 * Convert plain or markdown-formatted message text into clean semantic HTML so pasting into
 * rich-text editors (Docs, Notion, Slack, Gmail) keeps headings, lists, bold, code, and line breaks.
 */
function textToRichHtml(text: string): string {
  const normalized = text.replace(/\r\n/g, '\n');
  const lines = normalized.split('\n');
  const htmlParts: string[] = [];

  let i = 0;
  while (i < lines.length) {
    const line = lines[i];

    // Fenced code blocks
    if (/^\s*```/.test(line)) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++; // skip closing fence
      htmlParts.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`);
      continue;
    }

    // Blank line separator
    if (!line.trim()) {
      i++;
      continue;
    }

    // Headings (# .. ###)
    const headingMatch = line.match(/^(#{1,3})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      htmlParts.push(`<h${level}>${formatInlineMarkdown(headingMatch[2])}</h${level}>`);
      i++;
      continue;
    }

    // Unordered list block
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(`<li>${formatInlineMarkdown(lines[i].replace(/^\s*[-*•]\s+/, ''))}</li>`);
        i++;
      }
      htmlParts.push(`<ul>${items.join('')}</ul>`);
      continue;
    }

    // Ordered list block
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(`<li>${formatInlineMarkdown(lines[i].replace(/^\s*\d+\.\s+/, ''))}</li>`);
        i++;
      }
      htmlParts.push(`<ol>${items.join('')}</ol>`);
      continue;
    }

    // Paragraph (preserve internal single newlines as <br />)
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^\s*```/.test(lines[i]) &&
      !/^(#{1,3})\s+/.test(lines[i]) &&
      !/^\s*[-*•]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      paraLines.push(formatInlineMarkdown(lines[i]));
      i++;
    }
    htmlParts.push(`<p style="margin:0 0 8px 0;white-space:pre-wrap;">${paraLines.join('<br />')}</p>`);
  }

  return `<div>${htmlParts.join('')}</div>`;
}

async function copyMessageWithFormatting(rawText: string): Promise<void> {
  const plain = rawText;
  const html = textToRichHtml(rawText);

  if (typeof navigator !== 'undefined' && navigator.clipboard) {
    if (typeof ClipboardItem !== 'undefined' && typeof navigator.clipboard.write === 'function') {
      try {
        const item = new ClipboardItem({
          'text/plain': new Blob([plain], { type: 'text/plain' }),
          'text/html': new Blob([html], { type: 'text/html' }),
        });
        await navigator.clipboard.write([item]);
        return;
      } catch {
        // Fall through to plain clipboard write
      }
    }
    if (typeof navigator.clipboard.writeText === 'function') {
      await navigator.clipboard.writeText(plain);
      return;
    }
  }

  // Fallback for restricted/non-secure contexts
  const textarea = document.createElement('textarea');
  textarea.value = plain;
  textarea.style.position = 'fixed';
  textarea.style.opacity = '0';
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand('copy');
  document.body.removeChild(textarea);
}

interface CopyMessageButtonProps {
  text: string;
  side?: 'top' | 'bottom';
  className?: string;
}

export function CopyMessageButton({
  text,
  side = 'top',
  className,
}: CopyMessageButtonProps) {
  const [copied, setCopied] = React.useState(false);
  const timerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  React.useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const handleCopy = async () => {
    if (!text) return;
    try {
      await copyMessageWithFormatting(text);
      setCopied(true);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('[CopyMessageButton] Copy failed:', err);
    }
  };

  return (
    <Tooltip title={copied ? 'Copied' : 'Copy message'} side={side}>
      <button
        type="button"
        onClick={handleCopy}
        aria-label={copied ? 'Copied' : 'Copy message'}
        className={cn(
          'size-7 rounded-full flex items-center justify-center transition-all cursor-pointer',
          copied
            ? 'bg-white/[0.1] text-emerald-400 ring-2 ring-indigo-400/75'
            : 'text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.09]',
          className
        )}
      >
        {copied ? (
          <CheckCircle2 size={15} className="text-emerald-400" />
        ) : (
          <Copy size={14} />
        )}
      </button>
    </Tooltip>
  );
}
