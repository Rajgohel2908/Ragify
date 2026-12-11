/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  images: { unoptimized: true },
  async headers() {
    const apiOrigin = (process.env.NEXT_PUBLIC_API_URL || '').replace(/\/+$/, '');
    const connectSrc = [
      "'self'",
      'https:',
      apiOrigin,
      'http://localhost:*',
      'http://127.0.0.1:*',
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
  async rewrites() {
    let backendUrl = (
      process.env.BACKEND_URL ||
      process.env.NEXT_PUBLIC_API_URL ||
      'http://127.0.0.1:8000'
    )
      .trim()
      .replace(/\/+$/, '');
    if (backendUrl && !/^https?:\/\//i.test(backendUrl)) {
      backendUrl = `https://${backendUrl}`;
    } else if (/^http:\/\/(?!localhost\b|127\.0\.0\.1\b)/i.test(backendUrl)) {
      backendUrl = backendUrl.replace(/^http:\/\//i, 'https://');
    }
    return [
      { source: '/api/v1/auth/:path*', destination: `${backendUrl}/api/v1/auth/:path*` },
      { source: '/auth/:path*', destination: `${backendUrl}/auth/:path*` },
      { source: '/api/admin/:path*', destination: `${backendUrl}/admin/:path*` },
      { source: '/api/ready', destination: `${backendUrl}/ready` },
    ];
  },
};

module.exports = nextConfig;
