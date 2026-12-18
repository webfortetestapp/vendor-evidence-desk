import { ImageResponse } from "next/og";
import { SITE } from "@/lib/site";

export const alt = "Proofline: vendor answers, with proof";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const P = "M11.5 24.5V8.5h5.75a5.25 5.25 0 0 1 0 10.5H11.5";

/** Social preview: the brand, the promise, and a sample cited answer. */
export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%", height: "100%", display: "flex", background: SITE.background,
          padding: "64px 72px", fontFamily: "sans-serif", color: "#1d1d1b",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", width: 560 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
            <svg width="64" height="64" viewBox="0 0 32 32">
              <rect width="32" height="32" rx="8" fill={SITE.accent} />
              <path d={P} fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
              <circle cx="22.75" cy="24" r="2.1" fill="#9fd4bd" />
            </svg>
            <div style={{ fontSize: 40, fontWeight: 700, letterSpacing: -1 }}>{SITE.name}</div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
            <div style={{ fontSize: 66, fontWeight: 700, lineHeight: 1.05, letterSpacing: -2 }}>
              Vendor answers, with proof.
            </div>
            <div style={{ fontSize: 28, lineHeight: 1.35, color: "#5f5f5a" }}>
              Every fact links to the exact sentence on the vendor&apos;s own page.
            </div>
          </div>
          <div style={{ fontSize: 22, color: SITE.accent, fontWeight: 600 }}>Pricing · Contracts · Security</div>
        </div>

        <div style={{ display: "flex", alignItems: "center", marginLeft: 56, flex: 1 }}>
          <div
            style={{
              display: "flex", flexDirection: "column", gap: 18, width: "100%", background: "#fff",
              border: "2px solid #e4e3dc", borderRadius: 24, padding: 32,
            }}
          >
            <div style={{ fontSize: 20, color: "#5f5f5a" }}>Which plan includes single sign-on?</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 12, fontSize: 24, lineHeight: 1.35 }}>
              <div style={{ display: "flex" }}>
                <span style={{ background: "#e7f0ec", borderRadius: 8, padding: "2px 8px" }}>
                  Single sign-on with SAML is available on the Growth plan.
                </span>
              </div>
              <div style={{ display: "flex", fontSize: 17, color: SITE.accent, fontWeight: 600 }}>
                ↳ Fernpost · security page
              </div>
            </div>
            <div style={{ display: "flex", gap: 10 }}>
              <div style={{ fontSize: 16, padding: "6px 12px", borderRadius: 999, background: "#e7f0ec", color: SITE.accent }}>
                1 source cited
              </div>
              <div style={{ fontSize: 16, padding: "6px 12px", borderRadius: 999, background: "#e7f0ec", color: SITE.accent }}>
                0 unverified claims
              </div>
            </div>
          </div>
        </div>
      </div>
    ),
    size,
  );
}
