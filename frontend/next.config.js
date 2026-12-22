/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  experimental: {
    proxyTimeout: 120000,
  },
  images: {
    unoptimized: true,
  },
  // Strict Security Headers
  async headers() {
    const apiOrigin = (process.env.NEXT_PUBLIC_API_URL || '').replace(/\/+$/, '');
    const connectSrc = [
      "'self'",
      'https:',
      apiOrigin,
      'http://localhost:*',
      'http://127.0.0.1:*',
      'ws://localhost:*',
      'ws://127.0.0.1:*',
    ]
      .filter(Boolean)
      .join(' ');

    return [
      {
        source: '/:path*',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          {
            key: 'Content-Security-Policy',
            value: `default-src 'self'; script-src 'self' 'unsafe-eval' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://api.fontshare.com; font-src 'self' data: https://fonts.gstatic.com https://cdn.fontshare.com; img-src 'self' data: blob: https:; connect-src ${connectSrc}; frame-ancestors 'none';`,
          },
        ],
      },
    ];
  },
  // Explicit proxy allowlist (never wide-open)
  async rewrites() {
    let backendUrl = (
      process.env.BACKEND_URL ||
      process.env.NEXT_PUBLIC_API_URL ||
      'http://127.0.0.1:8000'
    ).trim().replace(/\/+$/, '');
    if (backendUrl && !/^https?:\/\//i.test(backendUrl)) {
      backendUrl = `https://${backendUrl}`;
    } else if (/^http:\/\/(?!localhost\b|127\.0\.0\.1\b)/i.test(backendUrl)) {
      backendUrl = backendUrl.replace(/^http:\/\//i, 'https://');
    }
    return [
      // Auth routes - support both /api/v1/auth and /auth
      { source: '/api/v1/auth/:path*', destination: `${backendUrl}/api/v1/auth/:path*` },
      { source: '/auth/:path*', destination: `${backendUrl}/auth/:path*` },
      // Connectors routes (exact route must precede /:path* and /api/v1/:path* catch-all)
      { source: '/api/v1/connectors', destination: `${backendUrl}/connectors` },
      { source: '/api/v1/connectors/:path*', destination: `${backendUrl}/connectors/:path*` },
      // Public Chat API & Hosted Chat routes
      { source: '/api/v1/:path*', destination: `${backendUrl}/v1/:path*` },
      // Persistent Workspace Chat & Insights routes
      { source: '/api/workspace-chat', destination: `${backendUrl}/workspace-chat` },
      { source: '/api/workspace-chat/:path*', destination: `${backendUrl}/workspace-chat/:path*` },
      { source: '/api/insights/:path*', destination: `${backendUrl}/insights/:path*` },
      // Spaces & Assistants routes
      { source: '/api/spaces', destination: `${backendUrl}/spaces` },
      { source: '/api/spaces/:path*', destination: `${backendUrl}/spaces/:path*` },
      { source: '/api/assistants', destination: `${backendUrl}/assistants` },
      { source: '/api/assistants/:path*', destination: `${backendUrl}/assistants/:path*` },
      { source: '/api/api-keys', destination: `${backendUrl}/api-keys` },
      { source: '/api/api-keys/:path*', destination: `${backendUrl}/api-keys/:path*` },
      // Tenant routes
      { source: '/api/tenants/:path*', destination: `${backendUrl}/tenants/:path*` },
      // Core RAG & Ingestion routes
      { source: '/api/sources', destination: `${backendUrl}/sources` },
      { source: '/api/sources/:path*', destination: `${backendUrl}/sources/:path*` },
      { source: '/api/documents/:path*', destination: `${backendUrl}/documents/:path*` },
      { source: '/api/upload', destination: `${backendUrl}/upload` },
      { source: '/api/upload/:path*', destination: `${backendUrl}/upload/:path*` },
      { source: '/api/reports/:path*', destination: `${backendUrl}/reports/:path*` },
      { source: '/api/proposals/:path*', destination: `${backendUrl}/proposals/:path*` },
      { source: '/api/index/:path*', destination: `${backendUrl}/index/:path*` },
      { source: '/api/index-runs', destination: `${backendUrl}/index-runs` },
      { source: '/api/index-runs/:path*', destination: `${backendUrl}/index-runs/:path*` },
      { source: '/api/retrieve/:path*', destination: `${backendUrl}/retrieve/:path*` },
      { source: '/api/kb-profile', destination: `${backendUrl}/kb-profile` },
      { source: '/api/pipeline-configs', destination: `${backendUrl}/pipeline-configs` },
      { source: '/api/pipeline-configs/:path*', destination: `${backendUrl}/pipeline-configs/:path*` },
      { source: '/api/recommendations', destination: `${backendUrl}/recommendations` },
      { source: '/api/recommendations/:path*', destination: `${backendUrl}/recommendations/:path*` },
      { source: '/api/ingest/:path*', destination: `${backendUrl}/ingest/:path*` },
      { source: '/api/query', destination: `${backendUrl}/query` },
      { source: '/api/queries', destination: `${backendUrl}/queries` },
      { source: '/api/queries/:path*', destination: `${backendUrl}/queries/:path*` },
      { source: '/api/eval/:path*', destination: `${backendUrl}/eval/:path*` },
      { source: '/api/doctor/:path*', destination: `${backendUrl}/doctor/:path*` },
      { source: '/api/recommender/:path*', destination: `${backendUrl}/recommender/:path*` },
      // Access routes
      { source: '/console/access', destination: `${backendUrl}/console/access` },
      { source: '/console/access/:path*', destination: `${backendUrl}/console/access/:path*` },
    ];
  },
};

module.exports = nextConfig;
