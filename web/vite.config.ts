/// <reference types="vitest/config" />
import { readFileSync } from 'node:fs'
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

import { securityHeaders, siteUrl, withSiteUrl } from './src/lib/site.ts'

const vercel = JSON.parse(readFileSync(path.resolve(import.meta.dirname, 'vercel.json'), 'utf8'))

/** Fill the absolute site URL into the Open Graph / Twitter tags of index.html. */
function siteUrlPlugin(): Plugin {
  const url = siteUrl(process.env)
  return { name: 'site-url', transformIndexHtml: (html) => withSiteUrl(html, url) }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss(), siteUrlPlugin()],
  // `pnpm preview` (and so the e2e tests) serves the build with vercel.json's security headers.
  preview: { headers: securityHeaders(vercel) },
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
    // View tests render the full real result list (~100 cards) in jsdom: slow on CI runners.
    testTimeout: 20_000,
    coverage: {
      provider: 'v8',
      include: ['src/engine/**/*.ts'],
      exclude: ['src/engine/**/*.test.ts', 'src/engine/__fixtures__/**'],
      thresholds: {
        'src/engine/**': { statements: 90, branches: 90, functions: 90, lines: 90 },
      },
    },
  },
})
