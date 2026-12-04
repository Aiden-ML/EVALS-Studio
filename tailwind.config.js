/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#0F172A',
        canvas: '#F8FAFC',
        subtle: '#F1F5F9',
        muted: '#475569',
        lightMuted: '#64748B',
        borderLight: '#CBD5E1',
        pink: {
          DEFAULT: '#FF71CE',
          soft: '#FCE7F3',
        },
        yellow: {
          DEFAULT: '#FFCE5C',
          soft: '#FEF9C3',
        },
        teal: {
          DEFAULT: '#86CCCA',
          soft: '#CCFBF1',
        },
        purple: {
          DEFAULT: '#6A7BB4',
          soft: '#E0E7FF',
        },
      },
      boxShadow: {
        memphis: '3px 3px 0px #0F172A',
        'memphis-lg': '4px 4px 0px #0F172A',
        'memphis-sm': '2px 2px 0px #0F172A',
        'memphis-press': '1px 1px 0px #0F172A',
      },
      fontFamily: {
        sans: ['"Inter"', '"PingFang SC"', '"Microsoft YaHei"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Fira Code"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
};
