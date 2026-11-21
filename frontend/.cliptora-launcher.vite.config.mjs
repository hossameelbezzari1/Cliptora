import {
  defineConfig,
  loadConfigFromFile,
} from 'vite';

import {
  existsSync,
} from 'node:fs';

import {
  resolve,
} from 'node:path';

export default defineConfig(async (env) => {

  const root = process.cwd();

  const candidates = [
    'vite.config.ts',
    'vite.config.mts',
    'vite.config.js',
    'vite.config.mjs',
    'vite.config.cts',
    'vite.config.cjs',
  ];

  const configFile = candidates
    .map((name) => resolve(root, name))
    .find((file) => existsSync(file));

  if (!configFile) {
    throw new Error(
      'Original Vite configuration not found.'
    );
  }

  const loaded = await loadConfigFromFile(
    env,
    configFile,
    root
  );

  if (!loaded) {
    throw new Error(
      'Unable to load original Vite config.'
    );
  }

  const apiTarget =
    process.env.CLIPTORA_API_URL;

  if (!apiTarget) {
    throw new Error(
      'CLIPTORA_API_URL is missing.'
    );
  }

  const frontendPort = Number(
    process.env.CLIPTORA_FRONTEND_PORT || 5173
  );

  const original = loaded.config;

  const server = {
    ...(original.server || {}),
  };

  const oldProxy = server.proxy || {};

  const otherProxies = {};

  // Preserve non-API proxies.
  // Remove old rules that intercept /api.
  for (const [key, value] of Object.entries(oldProxy)) {

    const normalized = key
      .replace(/^\^/, '')
      .replace(/\\\//g, '/');

    const interceptsApi =
      normalized === '/api' ||
      normalized.startsWith('/api/') ||
      normalized.startsWith('/api(') ||
      normalized.startsWith('/api?') ||
      normalized.startsWith('/api*');

    if (!interceptsApi) {
      otherProxies[key] = value;
    }
  }

  // This is a complete replacement of API proxy rules.
  // It is NOT a merge with the previous /api target.
  server.proxy = {
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      secure: false,
      ws: true,
    },
    ...otherProxies,
  };

  server.host = '127.0.0.1';
  server.port = frontendPort;
  server.strictPort = true;

  const finalConfig = {
    ...original,
    server,
  };

  console.log('');
  console.log('======================================');
  console.log(' CLIPTORA VITE API PROXY');
  console.log('======================================');
  console.log(' Target:', apiTarget);
  console.log(' Frontend port:', frontendPort);
  console.log(
    ' Active API proxy:',
    finalConfig.server.proxy['/api'].target
  );
  console.log('======================================');
  console.log('');

  return finalConfig;
});