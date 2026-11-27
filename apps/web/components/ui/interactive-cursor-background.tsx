// components/ui/interactive-cursor-background.tsx
'use client';

import { useEffect, useRef } from 'react';

interface Star {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  baseAlpha: number;
  twinkleSpeed: number;
  twinklePhase: number;
}

interface InteractiveCursorBackgroundProps {
  className?: string;
  glowColor1?: string; // Indigo
  glowColor2?: string; // Cyan
}

export function InteractiveCursorBackground({
  className = '',
  glowColor1 = 'rgba(96, 85, 246, 0.16)', // #6055F6
  glowColor2 = 'rgba(0, 194, 255, 0.10)', // #00C2FF
}: InteractiveCursorBackgroundProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let animationFrameId: number;
    let width = 0;
    let height = 0;

    // Mouse coordinates with physics smoothing
    let targetX = -1000;
    let targetY = -1000;
    let currentX = -1000;
    let currentY = -1000;
    let isMouseActive = false;

    const handleMouseMove = (e: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      targetX = e.clientX - rect.left;
      targetY = e.clientY - rect.top;
      if (!isMouseActive) {
        currentX = targetX;
        currentY = targetY;
      }
      isMouseActive = true;
    };

    const handleMouseLeave = () => {
      isMouseActive = false;
    };

    // Global listener on window ensures cursor is detected everywhere
    window.addEventListener('mousemove', handleMouseMove, { passive: true });
    window.addEventListener('mouseleave', handleMouseLeave, { passive: true });

    // Initialize stars
    let stars: Star[] = [];

    const initStars = (w: number, h: number) => {
      // Scale count gracefully with screen size (~75 to 110 stars)
      const count = Math.floor((w * h) / 11000);
      const starCount = Math.max(65, Math.min(count, 120));
      stars = [];

      for (let i = 0; i < starCount; i++) {
        stars.push({
          x: Math.random() * w,
          y: Math.random() * h,
          vx: (Math.random() - 0.5) * 0.35,
          vy: (Math.random() - 0.5) * 0.35,
          radius: Math.random() * 1.4 + 1.0,
          baseAlpha: Math.random() * 0.5 + 0.35,
          twinkleSpeed: Math.random() * 0.02 + 0.008,
          twinklePhase: Math.random() * Math.PI * 2,
        });
      }
    };

    const handleResize = () => {
      const parent = canvas.parentElement;
      if (!parent) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = parent.clientWidth;
      height = parent.clientHeight;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.scale(dpr, dpr);

      initStars(width, height);
    };

    handleResize();
    window.addEventListener('resize', handleResize);

    const MAX_LINE_DIST = 115;
    const CURSOR_LINE_DIST = 160;

    let time = 0;

    const render = () => {
      time += 0.02;

      // Smooth cursor lerp
      if (isMouseActive) {
        currentX += (targetX - currentX) * 0.12;
        currentY += (targetY - currentY) * 0.12;
      }

      ctx.clearRect(0, 0, width, height);

      // 1. Cursor Spotlight Glow
      if (isMouseActive && currentX > -500) {
        const spotlight = ctx.createRadialGradient(
          currentX,
          currentY,
          0,
          currentX,
          currentY,
          450
        );
        spotlight.addColorStop(0, glowColor1);
        spotlight.addColorStop(0.45, glowColor2);
        spotlight.addColorStop(1, 'transparent');

        ctx.fillStyle = spotlight;
        ctx.fillRect(0, 0, width, height);
      }

      // 2. Update stars & draw constellation lines between stars
      const starLen = stars.length;

      for (let i = 0; i < starLen; i++) {
        const s = stars[i];

        // Move star
        s.x += s.vx;
        s.y += s.vy;

        // Wrap around boundaries
        if (s.x < 0) s.x = width;
        else if (s.x > width) s.x = 0;
        if (s.y < 0) s.y = height;
        else if (s.y > height) s.y = 0;

        // Connect to other stars
        for (let j = i + 1; j < starLen; j++) {
          const s2 = stars[j];
          const dx = s.x - s2.x;
          const dy = s.y - s2.y;
          const dist = Math.sqrt(dx * dx + dy * dy);

          if (dist < MAX_LINE_DIST) {
            const alpha = (1 - dist / MAX_LINE_DIST) * 0.15;
            ctx.strokeStyle = `rgba(148, 163, 205, ${alpha})`;
            ctx.lineWidth = 0.8;
            ctx.beginPath();
            ctx.moveTo(s.x, s.y);
            ctx.lineTo(s2.x, s2.y);
            ctx.stroke();
          }
        }

        // Connect to cursor & apply subtle cursor interaction
        if (isMouseActive && currentX > -500) {
          const cdx = s.x - currentX;
          const cdy = s.y - currentY;
          const cdist = Math.sqrt(cdx * cdx + cdy * cdy);

          if (cdist < CURSOR_LINE_DIST) {
            const factor = 1 - cdist / CURSOR_LINE_DIST;
            // Glowing cyan constellation line to cursor!
            ctx.strokeStyle = `rgba(0, 194, 255, ${factor * 0.45})`;
            ctx.lineWidth = 1 + factor * 0.8;
            ctx.beginPath();
            ctx.moveTo(s.x, s.y);
            ctx.lineTo(currentX, currentY);
            ctx.stroke();

            // Gentle celestial magnetic pull
            s.x -= (cdx / cdist) * factor * 0.4;
            s.y -= (cdy / cdist) * factor * 0.4;
          }
        }
      }

      // 3. Draw individual twinkling stars
      for (let i = 0; i < starLen; i++) {
        const s = stars[i];
        const twinkle = Math.sin(time * 2 + s.twinklePhase) * 0.2;
        let alpha = Math.max(0.15, Math.min(1, s.baseAlpha + twinkle));
        let radius = s.radius;
        let color = `rgba(226, 232, 255, ${alpha})`;

        // Near cursor, star lights up with vibrant cyan/blue glow
        if (isMouseActive && currentX > -500) {
          const cdx = s.x - currentX;
          const cdy = s.y - currentY;
          const cdist = Math.sqrt(cdx * cdx + cdy * cdy);

          if (cdist < CURSOR_LINE_DIST) {
            const factor = 1 - cdist / CURSOR_LINE_DIST;
            radius = s.radius + factor * 1.5;
            alpha = Math.min(1, alpha + factor * 0.6);
            color = `rgba(0, 210, 255, ${alpha})`;

            // Outer star glow ring
            ctx.fillStyle = `rgba(96, 85, 246, ${factor * 0.35})`;
            ctx.beginPath();
            ctx.arc(s.x, s.y, radius + 2.5, 0, Math.PI * 2);
            ctx.fill();
          }
        }

        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(s.x, s.y, radius, 0, Math.PI * 2);
        ctx.fill();
      }

      animationFrameId = requestAnimationFrame(render);
    };

    let isDocumentVisible = true;
    const handleVisibilityChange = () => {
      if (document.hidden) {
        isDocumentVisible = false;
        cancelAnimationFrame(animationFrameId);
      } else if (!isDocumentVisible) {
        isDocumentVisible = true;
        animationFrameId = requestAnimationFrame(render);
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    animationFrameId = requestAnimationFrame(render);

    return () => {
      cancelAnimationFrame(animationFrameId);
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseleave', handleMouseLeave);
      window.removeEventListener('resize', handleResize);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [glowColor1, glowColor2]);

  return (
    <div className={`absolute inset-0 pointer-events-none overflow-hidden select-none z-0 ${className}`}>
      <canvas ref={canvasRef} className="w-full h-full block" />
    </div>
  );
}
