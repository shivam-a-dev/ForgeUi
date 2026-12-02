/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        background: 'rgb(var(--background) / <alpha-value>)',
        foreground: 'rgb(var(--foreground) / <alpha-value>)',
        card: {
          DEFAULT: 'rgb(var(--card) / <alpha-value>)',
          foreground: 'rgb(var(--card-foreground) / <alpha-value>)',
        },
        popover: {
          DEFAULT: 'rgb(var(--card) / <alpha-value>)',
          foreground: 'rgb(var(--card-foreground) / <alpha-value>)',
        },
        primary: {
          DEFAULT: 'rgb(var(--primary) / <alpha-value>)',
          foreground: 'rgb(var(--primary-foreground) / <alpha-value>)',
        },
        secondary: {
          DEFAULT: 'rgb(var(--secondary) / <alpha-value>)',
          foreground: 'rgb(var(--secondary-foreground) / <alpha-value>)',
        },
        muted: {
          DEFAULT: 'rgb(var(--muted) / <alpha-value>)',
          foreground: 'rgb(var(--muted-foreground) / <alpha-value>)',
        },
        accent: {
          DEFAULT: 'rgb(var(--accent) / <alpha-value>)',
          foreground: 'rgb(var(--accent-foreground) / <alpha-value>)',
        },
        destructive: {
          DEFAULT: 'rgb(var(--destructive) / <alpha-value>)',
          foreground: 'rgb(var(--destructive-foreground) / <alpha-value>)',
        },
        success: {
          DEFAULT: 'rgb(var(--success, 16 185 129) / <alpha-value>)',
          foreground: 'rgb(var(--success-foreground, 255 255 255) / <alpha-value>)',
        },
        warning: {
          DEFAULT: 'rgb(var(--warning, 217 119 6) / <alpha-value>)',
          foreground: 'rgb(var(--warning-foreground, 255 255 255) / <alpha-value>)',
        },
        danger: {
          DEFAULT: 'rgb(var(--danger, 225 29 72) / <alpha-value>)',
          foreground: 'rgb(var(--danger-foreground, 255 255 255) / <alpha-value>)',
        },
        info: {
          DEFAULT: 'rgb(var(--info, 2 132 199) / <alpha-value>)',
          foreground: 'rgb(var(--info-foreground, 255 255 255) / <alpha-value>)',
        },
        chart: {
          1: 'rgb(var(--chart-1, 99 102 241) / <alpha-value>)',
          2: 'rgb(var(--chart-2, 6 182 212) / <alpha-value>)',
          3: 'rgb(var(--chart-3, 16 185 129) / <alpha-value>)',
          4: 'rgb(var(--chart-4, 245 158 11) / <alpha-value>)',
          5: 'rgb(var(--chart-5, 236 72 153) / <alpha-value>)',
        },
        border: 'rgb(var(--border) / <alpha-value>)',
        input: 'rgb(var(--border) / <alpha-value>)',
        ring: 'rgb(var(--ring) / <alpha-value>)',
      },
      borderRadius: {
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
      },
      fontFamily: {
        sans: ['var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        heading: ['var(--font-heading)', 'var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['var(--font-mono)', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
};
