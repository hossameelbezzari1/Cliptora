import { defineConfig, loadEnv, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function appHtmlPlugin(appName: string, appTagline: string, appLocale: string): Plugin {
  const fullTitle = appTagline ? `${appName} — ${appTagline}` : appName
  return {
    name: 'cliptora-laravel-app-html',
    transformIndexHtml(html) {
      return html
        .replace(/<html\s+lang="[^"]*"/i, `<html lang="${escapeHtml(appLocale)}"`)
        .replace(/<title>.*?<\/title>/i, `<title>${escapeHtml(fullTitle)}</title>`)
    },
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '')
  const appName = (env.VITE_APP_NAME || env.APP_NAME || 'Cliptora').trim() || 'Cliptora'
  const appTagline = (env.VITE_APP_TAGLINE || env.APP_TAGLINE || 'AI Video Editor').trim() || 'AI Video Editor'
  const appDescription = (env.VITE_APP_DESCRIPTION || env.APP_DESCRIPTION || appTagline).trim() || appTagline
  const appVersion = (env.VITE_APP_VERSION || env.APP_VERSION || '3.0.5').trim() || '3.0.5'
  const appEnv = (env.VITE_APP_ENV || env.APP_ENV || env.ENVIRONMENT || mode || 'development').trim()
  const appLocale = (env.VITE_APP_LOCALE || env.APP_LOCALE || 'en').trim() || 'en'
  const appLogo = (env.VITE_APP_LOGO || env.APP_LOGO || '/assets/logo.png').trim() || '/assets/logo.png'
  const appLogoDark = (env.VITE_APP_LOGO_DARK || env.APP_LOGO_DARK || appLogo).trim() || appLogo
  const appFavicon = (env.VITE_APP_FAVICON || env.APP_FAVICON || appLogo).trim() || appLogo
  const appPrimaryColor = (env.VITE_APP_PRIMARY_COLOR || env.APP_PRIMARY_COLOR || '#7c3aed').trim() || '#7c3aed'
  const backendTarget = env.APP_BACKEND_URL || env.BACKEND_URL || 'http://127.0.0.1:8000'

  return {
    publicDir: 'public',
    plugins: [
      react(),
      tailwindcss(),
      appHtmlPlugin(appName, appTagline, appLocale),
    ],

    define: {
      'import.meta.env.VITE_APP_NAME': JSON.stringify(appName),
      'import.meta.env.VITE_APP_TAGLINE': JSON.stringify(appTagline),
      'import.meta.env.VITE_APP_DESCRIPTION': JSON.stringify(appDescription),
      'import.meta.env.VITE_APP_VERSION': JSON.stringify(appVersion),
      'import.meta.env.VITE_APP_ENV': JSON.stringify(appEnv),
      'import.meta.env.VITE_APP_LOCALE': JSON.stringify(appLocale),
      'import.meta.env.VITE_APP_LOGO': JSON.stringify(appLogo),
      'import.meta.env.VITE_APP_LOGO_DARK': JSON.stringify(appLogoDark),
      'import.meta.env.VITE_APP_FAVICON': JSON.stringify(appFavicon),
      'import.meta.env.VITE_APP_PRIMARY_COLOR': JSON.stringify(appPrimaryColor),
    },

    server: {
      host: '0.0.0.0',
      port: 5173,
      strictPort: true,

      allowedHosts: [
        'localhost',
        '127.0.0.1',
        'host.docker.internal',
      ],

      watch: {
        usePolling: true,
        interval: 300,
      },

      hmr: {
        clientPort: 5173,
      },

      proxy: {
        '/api/v1': {
          target: backendTarget,
          changeOrigin: true,
          ws: true,
        },

        '/storage': {
          target: backendTarget,
          changeOrigin: true,
        },

        '/n8n': {
          target: env.N8N_URL || 'http://127.0.0.1:5678',
          changeOrigin: true,
          ws: true,
          rewrite: path =>
            path.replace(/^\/n8n(?=\/|$)/, '') || '/',
        },

        // Forward Inertia SPA visits (`X-Inertia: true`) to FastAPI while letting
        // normal browser document loads and HMR modules stay on Vite.
        '/': {
          target: backendTarget,
          changeOrigin: true,
          bypass(req) {
            if (req.headers['x-inertia'] !== 'true') {
              return req.url
            }
          },
        },
      },
    },

    preview: {
      host: '0.0.0.0',
    },

    build: {
      outDir: 'public/build',
      emptyOutDir: true,
      copyPublicDir: false,
      rollupOptions: {
        output: {
          onlyExplicitManualChunks: true,
          manualChunks(id) {
            // Cache the graph engine independently from workflow UI updates.
            if (id.includes('/node_modules/@xyflow/') || id.includes('/node_modules/d3-')) {
              return 'flow-engine'
            }
          },
        },
      },
    },
  }
})
