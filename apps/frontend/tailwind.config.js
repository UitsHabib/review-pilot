/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './src/**/*.{js,jsx,ts,tsx}',
    './index.html',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Inter Variable"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono Variable"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      colors: {
        page: '#f4f5f7',
        surface: '#ffffff',
        ink: '#0e1525',
        body: '#344054',
        muted: '#475467',
        subtle: '#5b6475',
        line: '#e3e6ec',
        'line-strong': '#d5dae1',
        brand: {
          DEFAULT: '#3a4bdb',
          hover: '#2a37a8',
          soft: '#f0f2fe',
          ring: '#dde1fb',
        },
        warn: { line: '#f2c14e' },
        ok: '#16a34a',
      },
      borderRadius: {
        card: '0.75rem',
        panel: '0.875rem',
        control: '0.5rem',
      },
      keyframes: {
        'soft-pulse': {
          '0%, 100%': { opacity: '1', transform: 'scale(1)' },
          '50%': { opacity: '0.35', transform: 'scale(0.8)' },
        },
      },
      animation: {
        'soft-pulse': 'soft-pulse 1.6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};
