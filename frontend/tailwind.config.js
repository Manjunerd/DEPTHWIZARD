/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: '#1f2226', panel: '#272b30', raised: '#2f343a', hover: '#363b42', line: '#3b4048', soft: '#31363c' },
        fg: { DEFAULT: '#dfe3e8', muted: '#98a0aa', faint: '#6b737d' },
        steel: { DEFAULT: '#7aa7c7', strong: '#9cc3de', dim: '#4d6d85' },
        amber: { DEFAULT: '#e0a84a', dim: '#8a6a30' },
        ok: '#7fbf8f', warn: '#d9a441', bad: '#d4675c',
      },
      fontFamily: {
        sans: ['Barlow', 'Segoe UI', 'Helvetica Neue', 'Arial', 'sans-serif'],
        cond: ['"Barlow Semi Condensed"', 'Barlow', 'Segoe UI', 'Arial Narrow', 'sans-serif'],
      },
      boxShadow: { panel: '0 1px 0 rgba(255,255,255,0.03) inset, 0 8px 24px -12px rgba(0,0,0,0.6)' },
    },
  },
  plugins: [],
}
