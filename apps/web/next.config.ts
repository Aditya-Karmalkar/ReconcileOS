import type {NextConfig} from "next"

const apiOrigin = process.env.API_INTERNAL_URL?.replace(/\/+$/, "")
if (process.env.VERCEL && !apiOrigin) {
  throw new Error("Set API_INTERNAL_URL to the public HTTPS backend origin before deploying to Vercel.")
}
if (apiOrigin) {
  const parsed = new URL(apiOrigin)
  if (!["http:","https:"].includes(parsed.protocol) || parsed.username || parsed.password ||
      parsed.pathname !== "/" || parsed.search || parsed.hash) {
    throw new Error("API_INTERNAL_URL must be an HTTP(S) origin without credentials, paths, or query parameters.")
  }
  if (process.env.VERCEL && parsed.protocol !== "https:") {
    throw new Error("The Vercel deployment requires an HTTPS backend origin.")
  }
}

const config: NextConfig = {
  devIndicators: false,
  async rewrites() {
    const upstream = apiOrigin ?? "http://127.0.0.1:8000"
    return [{source:"/backend/:path*",destination:upstream + "/:path*"}]
  },
}
export default config
