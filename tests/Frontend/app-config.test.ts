import assert from 'node:assert/strict'
import test from 'node:test'

import {
  DEFAULT_APP_CONFIG,
  formatAppTitle,
  resolveAppConfig,
} from '../../resources/js/lib/appConfigCore.ts'

test('resolveAppConfig prefers Inertia shared app props over Vite env and defaults', () => {
  const cfg = resolveAppConfig(
    {
      name: 'Studio Atlas',
      tagline: 'AI Montage Suite',
      version: '4.1.0',
      env: 'production',
      debug: false,
      locale: 'fr',
      maxUploadMb: 500,
    },
    {
      VITE_APP_NAME: 'Env Name',
      VITE_APP_TAGLINE: 'Env Tagline',
      VITE_APP_VERSION: '1.0.0',
    },
  )

  assert.equal(cfg.name, 'Studio Atlas')
  assert.equal(cfg.tagline, 'AI Montage Suite')
  assert.equal(cfg.slug, 'studio-atlas')
  assert.equal(cfg.version, '4.1.0')
  assert.equal(cfg.env, 'production')
  assert.equal(cfg.debug, false)
  assert.equal(cfg.locale, 'fr')
  assert.equal(cfg.maxUploadMb, 500)
})

test('resolveAppConfig falls back to Vite env when Inertia shared props are absent', () => {
  const cfg = resolveAppConfig(null, {
    VITE_APP_NAME: 'CineFlow',
    VITE_APP_TAGLINE: 'Smart Editor',
    VITE_APP_ENV: 'production',
  })

  assert.equal(cfg.name, 'CineFlow')
  assert.equal(cfg.tagline, 'Smart Editor')
  assert.equal(cfg.slug, 'cineflow')
  assert.equal(cfg.debug, false)
})

test('resolveAppConfig falls back to safe defaults when inputs are blank', () => {
  const cfg = resolveAppConfig({ name: '   ', maxUploadMb: -10 }, { VITE_APP_NAME: '' })
  assert.equal(cfg.name, DEFAULT_APP_CONFIG.name)
  assert.equal(cfg.tagline, DEFAULT_APP_CONFIG.tagline)
  assert.equal(cfg.maxUploadMb, DEFAULT_APP_CONFIG.maxUploadMb)
})

test('formatAppTitle combines section and app name cleanly', () => {
  assert.equal(formatAppTitle('Dashboard', 'Atlas'), 'Dashboard — Atlas')
  assert.equal(formatAppTitle('', 'Atlas'), 'Atlas')
})

test('resolveAppConfig resolves nested branding assets and primary color with precedence', () => {
  const cfg = resolveAppConfig(
    {
      name: 'Example Application',
      description: 'Unified creative studio',
      branding: {
        logo: '/assets/light.svg',
        logoDark: '/assets/dark.svg',
        favicon: '/assets/fav.ico',
        primaryColor: '#2563eb',
      },
    },
    {
      VITE_APP_LOGO: '/assets/env.png',
      VITE_APP_PRIMARY_COLOR: '#000000',
    },
  )

  assert.equal(cfg.description, 'Unified creative studio')
  assert.equal(cfg.branding.logo, '/assets/light.svg')
  assert.equal(cfg.branding.logoDark, '/assets/dark.svg')
  assert.equal(cfg.branding.favicon, '/assets/fav.ico')
  assert.equal(cfg.branding.primaryColor, '#2563eb')
})
