/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './src/**/*.{js,jsx,ts,tsx}',
    './index.html',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Geist Variable"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"Geist Mono Variable"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      colors: {
        page: '#0f1512',
        surface: '#17201b',
        'surface-raised': '#1f2a24',
        ink: '#ecefe9',
        body: '#c9d1c9',
        muted: '#98a39b',
        subtle: '#758179',
        line: '#28332d',
        'line-strong': '#39473f',
        brand: {
          DEFAULT: '#e3b04b',
          hover: '#f0c165',
          ink: '#161a13',
          soft: '#2b2416',
          ring: '#4b3d20',
        },
        link: {
          DEFAULT: '#8ab4ff',
          hover: '#accaff',
          soft: '#17253a',
          ring: '#2c4568',
        },
        warn: {
          bg: '#2a2418',
          fg: '#e4bd72',
          line: '#4a3d22',
        },
        ok: '#6fcb8a',
        'st-running': { bg: '#2c2314', fg: '#f0b95e', dot: '#f0b95e' },
        'st-waiting': { bg: '#2a2418', fg: '#dcb46f', dot: '#d6a44a' },
        'st-attention': { bg: '#2f1a1a', fg: '#f18d84', dot: '#e56f64' },
        'st-done': { bg: '#14271e', fg: '#8fd3a3', dot: '#6fcb8a' },
        'st-stopped': { bg: '#20282a', fg: '#94a3a8', dot: '#78878d' },
      },
      borderRadius: {
        card: '0.875rem',
        panel: '0.95rem',
        control: '0.625rem',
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
