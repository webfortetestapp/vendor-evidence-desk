import { ImageResponse } from "next/og";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

/** Home-screen icon: the Proofline mark on a full square (iOS rounds the corners itself). */
export default function AppleIcon() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", background: "#2f5d50" }}>
        <svg width="180" height="180" viewBox="0 0 32 32">
          <path
            d="M11.5 24.5V8.5h5.75a5.25 5.25 0 0 1 0 10.5H11.5"
            fill="none"
            stroke="#fff"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="22.75" cy="24" r="2.1" fill="#9fd4bd" />
        </svg>
      </div>
    ),
    size,
  );
}
