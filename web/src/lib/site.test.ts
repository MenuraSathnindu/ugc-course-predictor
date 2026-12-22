import { describe, expect, it } from 'vitest'

import { headersFor, securityHeaders, SITE_URL_TOKEN, siteUrl, withSiteUrl } from './site'

describe('siteUrl (absolute URL for Open Graph tags, set at build time)', () => {
  it('uses SITE_URL when set, without a trailing slash', () => {
    expect(siteUrl({ SITE_URL: 'https://example.org/' })).toBe('https://example.org')
  })

  it("falls back to Vercel's production domain, which has no scheme", () => {
    expect(siteUrl({ VERCEL_PROJECT_PRODUCTION_URL: 'ugc.vercel.app' })).toBe(
      'https://ugc.vercel.app',
    )
    expect(
      siteUrl({ SITE_URL: 'https://a.org', VERCEL_PROJECT_PRODUCTION_URL: 'b.vercel.app' }),
    ).toBe('https://a.org')
  })

  it('is empty locally, which leaves root-relative URLs', () => {
    expect(siteUrl({})).toBe('')
    expect(siteUrl({ SITE_URL: '', VERCEL_PROJECT_PRODUCTION_URL: '' })).toBe('')
  })

  it('withSiteUrl replaces every token', () => {
    const html = `<meta content="${SITE_URL_TOKEN}/og.png"><meta content="${SITE_URL_TOKEN}/">`
    expect(withSiteUrl(html, 'https://x.org')).toBe(
      '<meta content="https://x.org/og.png"><meta content="https://x.org/">',
    )
    expect(withSiteUrl(html, '')).toBe('<meta content="/og.png"><meta content="/">')
  })
})

describe('vercel.json header rules', () => {
  const config = {
    headers: [
      { source: '/(.*)', headers: [{ key: 'X-A', value: '1' }] },
      { source: '/assets/(.*)', headers: [{ key: 'Cache-Control', value: 'immutable' }] },
      { source: '/', headers: [{ key: 'Cache-Control', value: 'no-cache' }] },
    ],
  }

  it('collects the headers of every rule whose source matches the whole path', () => {
    expect(headersFor(config, '/assets/a.js')).toEqual({ 'X-A': '1', 'Cache-Control': 'immutable' })
    expect(headersFor(config, '/')).toEqual({ 'X-A': '1', 'Cache-Control': 'no-cache' })
    expect(headersFor(config, '/x/assets/a.js')).toEqual({ 'X-A': '1' })
  })

  it('refuses two matching rules that set the same header', () => {
    const clash = {
      headers: [...config.headers, { source: '/(.*)', headers: [{ key: 'x-a', value: '2' }] }],
    }
    expect(() => headersFor(clash, '/')).toThrow(/x-a/i)
  })

  it('securityHeaders are the headers sent on every path (the preview server uses them)', () => {
    expect(securityHeaders(config)).toEqual({ 'X-A': '1' })
  })
})
