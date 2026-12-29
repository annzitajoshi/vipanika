/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        'espresso': '#3B261D',
        'espresso-hover': '#4E3428',
        'roast': '#784D25',
        'roast-hover': '#633F1E',
        'cream-tint': '#F3E8DC',
        'canvas': '#F4EFE6',
        'surface': '#FFFDF9',
        'surface-subtle': '#F8F4EC',
        'ink-main': '#2C1E16',
        'ink-secondary': '#6B584C',
        'ink-muted': '#8C7A6E',
        'hairline': '#E5DDD0',
        'amber-bg': '#FEF3C7',
        'amber-ink': '#92400E',
        'emerald-bg': '#DCFCE7',
        'emerald-ink': '#166534',
        'red-bg': '#FEE2E2',
        'red-ink': '#991B1B',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        soft: '0 1px 3px 0 rgba(59, 38, 29, 0.06), 0 1px 2px -1px rgba(59, 38, 29, 0.04)',
        tooltip: '0 8px 20px -4px rgba(59, 38, 29, 0.16)',
      },
    },
  },
  plugins: [],
}
