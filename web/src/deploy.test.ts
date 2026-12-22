// Deployment files: vercel.json headers, index.html meta tags, robots.txt, favicon, OG image.
import { describe, expect, it } from 'vitest'

import indexHtml from '../index.html?raw'
import favicon from '../public/favicon.svg?raw'
import ogImage from '../public/og-image.png?inline'
import robots from '../public/robots.txt?raw'
import vercel from '../vercel.json'

import { headersFor, SITE_URL_TOKEN } from './lib/site'

const DESCRIPTION =
  'Estimate your Sri Lankan university options from your district, stream and A/L Z-score. Unofficial, based on UGC cut-offs.'

function csp(path: string): Record<string, string[]> {
  const value = headersFor(vercel, path)['Content-Security-Policy']
  expect(value).toBeTruthy()
  return Object.fromEntries(
    value!
      .split(';')
      .map((d) => d.trim().split(/\s+/))
      .filter((parts) => parts[0])
      .map(([name, ...sources]) => [name!, sources]),
  )
}

describe('vercel.json: security headers on every path', () => {
  const paths = ['/', '/index.html', '/assets/index-a1.js', '/data/params.json', '/robots.txt']

  it('a strict Content-Security-Policy: own origin only, no eval, no blob:, no framing', () => {
    // One exception: inline <style> elements (not style attributes, never scripts). Radix
    // Dialog's scroll lock (react-remove-scroll) injects one, with a scrollbar width that
    // varies, so no hash can cover it; the e2e run under this CSP found nothing else.
    const inlineStyleElements = ["'self'", "'unsafe-inline'"]
    for (const path of paths) {
      const p = csp(path)
      expect(p['default-src']).toEqual(["'self'"])
      expect(p['script-src']).toEqual(["'self'"])
      // The engine runs in a module worker built to its own file (assets/engine.worker-*.js).
      expect(p['worker-src']).toEqual(["'self'"])
      expect(p['connect-src']).toEqual(["'self'"])
      expect(p['font-src']).toEqual(["'self'"])
      expect(p['img-src']).toEqual(["'self'"])
      expect(p['style-src']).toEqual(["'self'"])
      expect(p['style-src-elem']).toEqual(inlineStyleElements)
      expect(p['manifest-src']).toEqual(["'self'"])
      expect(p['object-src']).toEqual(["'none'"])
      expect(p['base-uri']).toEqual(["'none'"])
      expect(p['form-action']).toEqual(["'none'"])
      expect(p['frame-ancestors']).toEqual(["'none'"])
      for (const [name, sources] of Object.entries(p)) {
        if (name === 'style-src-elem') continue
        for (const s of sources) {
          expect(s, `${name} ${s}`).toMatch(/^'(self|none)'$/)
        }
      }
    }
  })

  it('no referrer, no MIME sniffing, no camera, microphone or geolocation', () => {
    for (const path of paths) {
      const h = headersFor(vercel, path)
      expect(h['Referrer-Policy']).toBe('no-referrer')
      expect(h['X-Content-Type-Options']).toBe('nosniff')
      const perms = h['Permissions-Policy']!.split(',').map((s) => s.trim())
      expect(perms).toEqual(
        expect.arrayContaining(['camera=()', 'microphone=()', 'geolocation=()']),
      )
    }
  })
})

describe('vercel.json: caching', () => {
  const cache = (path: string) => headersFor(vercel, path)['Cache-Control']

  it('hashed build assets (JS, CSS, worker, fonts) are immutable for a year', () => {
    for (const path of [
      '/assets/index-BNnedz6t.js',
      '/assets/engine.worker-BbLn3_dx.js',
      '/assets/index-nKovamol.css',
      '/assets/noto-sans-latin-wght-normal-BYSzYMf3.woff2',
    ]) {
      expect(cache(path)).toBe('public, max-age=31536000, immutable')
    }
  })

  it('data JSON is revalidated on every use, so a data update shows up straight away', () => {
    for (const name of ['params', 'series', 'courses', 'districts', 'streams', 'universities']) {
      expect(cache(`/data/${name}.json`)).toBe('public, max-age=0, must-revalidate')
    }
  })

  it('index.html is never served from cache without revalidating', () => {
    expect(cache('/')).toBe('no-cache')
    expect(cache('/index.html')).toBe('no-cache')
  })
})

describe('index.html', () => {
  const doc = new DOMParser().parseFromString(indexHtml, 'text/html')
  const meta = (attr: 'name' | 'property', key: string) =>
    doc.querySelector(`meta[${attr}="${key}"]`)?.getAttribute('content')

  it('is in English, with an unofficial title, the description and the favicon', () => {
    expect(doc.documentElement.lang).toBe('en')
    expect(doc.title).toBe('UGC Course Predictor (unofficial estimate)')
    expect(meta('name', 'description')).toBe(DESCRIPTION)
    expect(doc.querySelector('link[rel="icon"]')?.getAttribute('href')).toBe('/favicon.svg')
  })

  it('has Open Graph and Twitter tags with an absolute image URL set at build time', () => {
    expect(meta('property', 'og:type')).toBe('website')
    expect(meta('property', 'og:title')).toBe(doc.title)
    expect(meta('property', 'og:description')).toBe(DESCRIPTION)
    expect(meta('property', 'og:url')).toBe(`${SITE_URL_TOKEN}/`)
    expect(meta('property', 'og:image')).toBe(`${SITE_URL_TOKEN}/og-image.png`)
    expect(meta('property', 'og:image:width')).toBe('1200')
    expect(meta('property', 'og:image:height')).toBe('630')
    expect(meta('property', 'og:image:alt')).toMatch(/unofficial/i)
    expect(meta('name', 'twitter:card')).toBe('summary_large_image')
    expect(meta('name', 'twitter:title')).toBe(doc.title)
    expect(meta('name', 'twitter:description')).toBe(DESCRIPTION)
    expect(meta('name', 'twitter:image')).toBe(`${SITE_URL_TOKEN}/og-image.png`)
  })
})

describe('public files', () => {
  it('robots.txt allows all crawlers', () => {
    expect(robots).toMatch(/^User-agent: \*\nAllow: \/\n/)
  })

  it('the OG image is a 1200×630 PNG', () => {
    const bytes = Uint8Array.from(atob(ogImage.split(',')[1]!), (c) => c.charCodeAt(0))
    expect([...bytes.slice(1, 4)].map((b) => String.fromCharCode(b)).join('')).toBe('PNG')
    const view = new DataView(bytes.buffer)
    expect([view.getUint32(16), view.getUint32(20)]).toEqual([1200, 630])
  })

  it('the favicon is a plain SVG drawn without text or external references', () => {
    expect(favicon).toMatch(/^<svg [^>]*viewBox=/)
    expect(favicon).not.toMatch(/<text|href=|url\(/)
  })
})
