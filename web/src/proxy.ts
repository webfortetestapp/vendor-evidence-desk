import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// Optimistic check only: pages without a session cookie go to sign-in. The API verifies the
// session itself on every request, so a forged or expired cookie still gets nothing.
export function proxy(request: NextRequest) {
  if (request.cookies.has("ved_session")) return NextResponse.next();
  const url = new URL("/login", request.url);
  if (request.nextUrl.pathname !== "/") url.searchParams.set("next", request.nextUrl.pathname);
  return NextResponse.redirect(url);
}

export const config = {
  // Everything except the API, Next.js assets, the mock vendor sites, files and the sign-in page.
  matcher: ["/((?!api|_next/static|_next/image|demo-vendors|login|apple-icon|opengraph-image|twitter-image|.*\\..*).*)"],
};
