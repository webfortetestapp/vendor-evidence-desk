import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

/** Only the sign-in page is public; everything else needs a session. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: ["/login"], disallow: ["/api/", "/vendors", "/demo-vendors/"] },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
