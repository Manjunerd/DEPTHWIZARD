import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
export default defineConfig({
  plugins: [react()],
  define: { 'import.meta.env.VITE_API_URL': JSON.stringify('http://localhost:8000') },
  test: {
    environment: 'jsdom', setupFiles: ['tests/setup.ts'], testTimeout: 60000, hookTimeout: 60000, include: ['tests/**/*.test.{ts,tsx}'],
    // R3F/Three.js leaves module-level WebGL/reconciler state that leaks across parallel worker forks; running
    // all files in one worker keeps the suite deterministic (see tests/r3f.test.tsx).
    pool: 'forks', poolOptions: { forks: { singleFork: true } },
  },
})
