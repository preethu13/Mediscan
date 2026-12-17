const backend = process.env.RX_BACKEND_URL || 'http://127.0.0.1:8000'
const isExport = process.env.NEXT_EXPORT === '1'

/** @type {import('next').NextConfig} */
const nextConfig = {
  images: { unoptimized: true },
  ...(isExport
    ? { output: 'export' }
    : {
        async rewrites() {
          return [
            { source: '/api/:path*', destination: `${backend}/api/:path*` },
            { source: '/healthz', destination: `${backend}/healthz` },
          ]
        },
        async headers() {
          return [
            {
              source: '/:path*',
              headers: [
                { key: 'X-Content-Type-Options', value: 'nosniff' },
                { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
                { key: 'X-Frame-Options', value: 'SAMEORIGIN' },
                { key: 'Permissions-Policy', value: 'microphone=(), geolocation=()' },
              ],
            },
          ]
        },
      }),
}

export default nextConfig
