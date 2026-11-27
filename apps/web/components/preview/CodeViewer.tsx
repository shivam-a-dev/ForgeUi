// components/preview/CodeViewer.tsx
'use client';

import * as React from 'react';
import { EditorState } from '@codemirror/state';
import { EditorView, lineNumbers, highlightActiveLineGutter } from '@codemirror/view';
import {
  HighlightStyle,
  syntaxHighlighting,
  bracketMatching,
  foldGutter,
} from '@codemirror/language';
import { tags } from '@lezer/highlight';
import { javascript } from '@codemirror/lang-javascript';
import { css } from '@codemirror/lang-css';
import { html } from '@codemirror/lang-html';
import { cn } from 'cn';

interface CodeViewerProps {
  code: string;
  filePath: string;
  className?: string;
}

// Custom dark syntax highlighting theme matching VS Code / Lovable
const darkHighlightStyle = HighlightStyle.define([
  { tag: tags.keyword, color: '#c678dd' },
  { tag: [tags.name, tags.deleted, tags.character, tags.propertyName, tags.macroName], color: '#e06c75' },
  { tag: [tags.function(tags.variableName), tags.labelName], color: '#61afef' },
  { tag: [tags.color, tags.constant(tags.name), tags.standard(tags.name)], color: '#d19a66' },
  { tag: [tags.definition(tags.name), tags.separator], color: '#abb2bf' },
  { tag: [tags.typeName, tags.className, tags.number, tags.changed, tags.annotation, tags.modifier, tags.self, tags.namespace], color: '#e5c07b' },
  { tag: [tags.operator, tags.operatorKeyword, tags.url, tags.escape, tags.regexp, tags.link, tags.special(tags.string)], color: '#56b6c2' },
  { tag: [tags.meta, tags.comment], color: '#5c6370', fontStyle: 'italic' },
  { tag: tags.strong, fontWeight: 'bold' },
  { tag: tags.emphasis, fontStyle: 'italic' },
  { tag: tags.link, color: '#56b6c2', textDecoration: 'underline' },
  { tag: tags.heading, fontWeight: 'bold', color: '#e06c75' },
  { tag: [tags.atom, tags.bool, tags.special(tags.variableName)], color: '#d19a66' },
  { tag: [tags.processingInstruction, tags.string, tags.inserted], color: '#98c379' },
  { tag: tags.invalid, color: '#ffffff' },
]);

// Custom dark editor theme
const darkEditorTheme = EditorView.theme(
  {
    '&': {
      color: '#e2e8f0',
      backgroundColor: '#17181b',
      height: '100%',
      fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
      fontSize: '12px',
    },
    '.cm-content': {
      caretColor: '#fff',
      padding: '12px 0',
    },
    '.cm-line': {
      padding: '0 16px',
      lineHeight: '1.6',
    },
    '.cm-gutters': {
      backgroundColor: '#141517',
      color: '#64748b',
      border: 'none',
      borderRight: '1px solid rgba(255, 255, 255, 0.06)',
      paddingRight: '8px',
      userSelect: 'none',
    },
    '.cm-lineNumbers .cm-gutterElement': {
      padding: '0 8px 0 16px',
      minWidth: '32px',
      textAlign: 'right',
    },
    '.cm-activeLineGutter': {
      backgroundColor: 'transparent',
      color: '#cbd5e1',
    },
    '.cm-activeLine': {
      backgroundColor: 'rgba(255, 255, 255, 0.02)',
    },
    '.cm-selectionBackground, ::selection': {
      backgroundColor: 'rgba(56, 189, 248, 0.2) !important',
    },
    '.cm-scroller': {
      overflow: 'auto',
      fontFamily: 'inherit',
    },
  },
  { dark: true }
);

function getLanguageExtension(filePath: string) {
  const lower = filePath.toLowerCase();
  if (lower.endsWith('.tsx') || lower.endsWith('.jsx')) {
    return javascript({ jsx: true, typescript: true });
  }
  if (lower.endsWith('.ts')) {
    return javascript({ jsx: false, typescript: true });
  }
  if (lower.endsWith('.js') || lower.endsWith('.mjs')) {
    return javascript({ jsx: false, typescript: false });
  }
  if (lower.endsWith('.json') || lower.includes('config') || lower.endsWith('rc')) {
    return javascript({ jsx: false, typescript: false });
  }
  if (lower.endsWith('.css')) {
    return css();
  }
  if (lower.endsWith('.html')) {
    return html();
  }
  return [];
}

export default function CodeViewer({ code, filePath, className }: CodeViewerProps) {
  const containerRef = React.useRef<HTMLDivElement>(null);
  const viewRef = React.useRef<EditorView | null>(null);

  React.useEffect(() => {
    if (!containerRef.current) return;

    const langExt = getLanguageExtension(filePath);

    const state = EditorState.create({
      doc: code,
      extensions: [
        lineNumbers(),
        highlightActiveLineGutter(),
        bracketMatching(),
        foldGutter(),
        langExt,
        darkEditorTheme,
        syntaxHighlighting(darkHighlightStyle),
        EditorState.readOnly.of(true),
        EditorView.editable.of(false),
        EditorView.lineWrapping,
      ],
    });

    const view = new EditorView({
      state,
      parent: containerRef.current,
    });

    viewRef.current = view;

    return () => {
      view.destroy();
      viewRef.current = null;
    };
  }, [filePath]);

  // Update doc if code changes without re-creating view
  React.useEffect(() => {
    const view = viewRef.current;
    if (!view) return;

    const currentDoc = view.state.doc.toString();
    if (currentDoc !== code) {
      view.dispatch({
        changes: { from: 0, to: currentDoc.length, insert: code },
      });
    }
  }, [code]);

  return (
    <div
      ref={containerRef}
      className={cn('h-full w-full overflow-hidden', className)}
    />
  );
}
