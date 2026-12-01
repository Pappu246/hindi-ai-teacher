import type { NextConfig } from 'next';
const nextConfig: NextConfig = {
  allowedDevOrigins: ['*.e2b.app'],
  async rewrites() {
    const backend = process.env.INTERNAL_API_BASE_URL || 'http://127.0.0.1:8000';
    return [{source:'/api/topics/:path*', destination:`${backend}/api/topics/:path*`}];
  },
};
export default nextConfig;
