// Build-time helpers, used by vite.config.ts (and tested here): the site's absolute URL for the
// Open Graph tags, and the response headers vercel.json sets.

/** Placeholder in index.html, replaced at build time by the site's absolute URL. */
export const SITE_URL_TOKEN = '__SITE_URL__'

/**
 * The site's absolute URL without a trailing slash: SITE_URL if set, else Vercel's production
 * domain (VERCEL_PROJECT_PRODUCTION_URL, set during Vercel builds, previews included), else ''
 * (local builds: the tags keep root-relative URLs).
 */
export function siteUrl(env: Record<string, string | undefined>): string {
  if (env.SITE_URL) return env.SITE_URL.replace(/\/+$/, '')
  if (env.VERCEL_PROJECT_PRODUCTION_URL) return `https://${env.VERCEL_PROJECT_PRODUCTION_URL}`
  return ''
}

export function withSiteUrl(html: string, url: string): string {
  return html.replaceAll(SITE_URL_TOKEN, url)
}

type HeaderRule = { source: string; headers: { key: string; value: string }[] }
type VercelConfig = { headers?: HeaderRule[] }

/**
 * Headers Vercel sends for a path: those of every rule whose source matches the whole path.
 * Sources here are plain regular expressions (no :params). Two matching rules may not set the
 * same header, so the result never depends on rule order.
 */
export function headersFor(config: VercelConfig, path: string): Record<string, string> {
  const out: Record<string, string> = {}
  const seen = new Set<string>()
  for (const rule of config.headers ?? []) {
    if (!new RegExp(`^${rule.source}$`).test(path)) continue
    for (const { key, value } of rule.headers) {
      if (seen.has(key.toLowerCase())) throw new Error(`${key} is set twice for ${path}`)
      seen.add(key.toLowerCase())
      out[key] = value
    }
  }
  return out
}

/** The headers of the catch-all rule: sent on every response. */
export function securityHeaders(config: VercelConfig): Record<string, string> {
  const rule = config.headers?.find((r) => r.source === '/(.*)')
  return Object.fromEntries((rule?.headers ?? []).map((h) => [h.key, h.value]))
}
