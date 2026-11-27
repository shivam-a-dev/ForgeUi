// hooks/useTypewriterPlaceholder.ts
'use client';

import { useState, useEffect } from 'react';

const PLACEHOLDER_PREFIXES: Record<'plan' | 'build', string> = {
  plan: 'Ask Forge UI to ',
  build: 'Ask Forge UI to build ',
};

const PLACEHOLDER_SUGGESTIONS = [
  'modern SaaS analytics dashboard...',
  'interactive LMS course platform with progress tracking...',
  'collaborative Kanban project management board...',
  'modern e-commerce storefront with cart & checkout...',
  'mobile-first crypto trading wallet...',
  'landing page for an AI developer platform...',
];

export function useTypewriterPlaceholder(mode: 'plan' | 'build') {
  const [placeholderText, setPlaceholderText] = useState('Ask Forge to create a...');

  useEffect(() => {
    let isMounted = true;
    let phraseIdx = 0;
    let charIdx = 0;
    let isDeleting = false;
    let timer: NodeJS.Timeout;
    const prefix = PLACEHOLDER_PREFIXES[mode];

    const typeLoop = () => {
      if (!isMounted) return;
      const currentSuffix = PLACEHOLDER_SUGGESTIONS[phraseIdx];

      if (!isDeleting) {
        charIdx++;
        setPlaceholderText(`${prefix}${currentSuffix.slice(0, charIdx)}`);
        if (charIdx === currentSuffix.length) {
          isDeleting = true;
          timer = setTimeout(typeLoop, 2200);
          return;
        }
        timer = setTimeout(typeLoop, 55);
      } else {
        charIdx--;
        setPlaceholderText(`${prefix}${currentSuffix.slice(0, charIdx)}`);
        if (charIdx === 0) {
          isDeleting = false;
          phraseIdx = (phraseIdx + 1) % PLACEHOLDER_SUGGESTIONS.length;
          timer = setTimeout(typeLoop, 400);
          return;
        }
        timer = setTimeout(typeLoop, 25);
      }
    };

    timer = setTimeout(typeLoop, 600);
    return () => {
      isMounted = false;
      clearTimeout(timer);
    };
  }, [mode]);

  return placeholderText;
}
