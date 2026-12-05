"use client";

import React from "react";

interface Props {
  size?: number;
  variant?: "badge" | "watermark";
}

export default function NaLogo({ size = 40, variant = "badge" }: Props) {
  if (variant === "watermark") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 120 120"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        style={{ opacity: 0.08, pointerEvents: "none" }}
      >
        <path d="M22 72V28H34L54 58V28H65V72H53L33 42V72H22Z" fill="#FFFFFF" />
        <path d="M62 72L80 28H92L108 72H96L92 61H78L74 72H62ZM81 51H89L85 39L81 51Z" fill="#FFFFFF" />
        <path
          d="M18 82C34 77 48 80 60 88C72 80 86 77 102 82V90C86 85 72 88 60 95C48 88 34 85 18 90V82Z"
          fill="#FFFFFF"
        />
        <path
          d="M18 95C34 90 48 93 60 100C72 93 86 90 102 95V101C86 96 72 99 60 106C48 99 34 96 18 101V95Z"
          fill="#FFFFFF"
        />
      </svg>
    );
  }

  return (
    <div
      style={{
        width: size,
        height: size,
        borderRadius: Math.round(size * 0.22),
        background: "#FF5A00",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        boxShadow: "0 4px 12px rgba(255, 90, 0, 0.32)",
        flexShrink: 0,
      }}
    >
      <svg
        width={Math.round(size * 0.78)}
        height={Math.round(size * 0.78)}
        viewBox="0 0 120 120"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path d="M20 72V26H33L53 56V26H64V72H52L32 42V72H20Z" fill="#FFFFFF" />
        <path d="M60 72L78 26H91L108 72H95L91 61H76L72 72H60ZM79 51H88L83.5 38L79 51Z" fill="#FFFFFF" />
        <path
          d="M16 82C33 77 48 80 60 88C72 80 87 77 104 82V90C87 85 72 88 60 95C48 88 33 85 16 90V82Z"
          fill="#FFFFFF"
        />
        <path
          d="M16 95C33 90 48 93 60 100C72 93 87 90 104 95V101C87 96 72 99 60 106C48 99 33 96 16 101V95Z"
          fill="#FFFFFF"
        />
      </svg>
    </div>
  );
}

