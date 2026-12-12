'use client';

import * as React from 'react';
import { cn } from 'cn';

interface ScrubTextProps {
  text: string;
  charClass: string;
}

/**
 * Splits a sentence into word-grouped character spans so GSAP ScrollTrigger
 * can scrub character-by-character opacity 1:1 with scroll without breaking words.
 */
export function ScrubText({ text, charClass }: ScrubTextProps) {
  const words = text.split(' ');
  return (
    <>
      {words.map((word, wIdx) => (
        <span key={wIdx} className="inline-block whitespace-nowrap mr-[0.26em]">
          {word.split('').map((ch, cIdx) => (
            <span key={cIdx} className={cn(charClass, 'inline-block')}>
              {ch}
            </span>
          ))}
        </span>
      ))}
    </>
  );
}
