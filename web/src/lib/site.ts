/** Product name, copy and public URL shared by metadata, the manifest and social images. */
export const SITE = {
  name: "Proofline",
  tagline: "Vendor answers, with proof",
  description:
    "Ask about vendor pricing, contracts and security, and get answers where every fact links to the exact sentence on the vendor's own page.",
  accent: "#2f5d50",
  background: "#fafaf7",
};

/** Absolute site URL: the production domain on Vercel, localhost in development. */
export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL
  ? process.env.NEXT_PUBLIC_SITE_URL
  : process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
    : "http://localhost:3000";
