"use client";

import React, { useEffect, useState } from "react";
import type { DiagramAnnotation } from "@/types/naai";
import { getAuthToken, getDiagramImageUrl } from "@/services/api";

interface Props {
  diagramId?: string;
  diagramImageUrl?: string | null;
  caption?: string;
  annotations?: DiagramAnnotation[];
  isActive?: boolean;
}

export default function BiologySvgDiagrams({
  diagramId,
  diagramImageUrl,
  caption,
  annotations = [],
  isActive = false,
}: Props) {
  const [blobSrc, setBlobSrc] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    if (!diagramImageUrl) {
      setBlobSrc(null);
      return;
    }
    const token = getAuthToken();
    fetch(getDiagramImageUrl(diagramImageUrl), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((res) => (res.ok ? res.blob() : null))
      .then((blob) => {
        if (active && blob) {
          objectUrl = URL.createObjectURL(blob);
          setBlobSrc(objectUrl);
        }
      })
      .catch(() => {
        if (active) setBlobSrc(null);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [diagramImageUrl]);
  const renderSvg = () => {
    switch (diagramId) {
      case "taxonomic_hierarchy":
        return (
          <svg viewBox="0 0 680 360" style={{ width: "100%", height: "auto", maxHeight: 360 }}>
            <defs>
              <marker id="arrowTax" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
                <path d="M0,0 L0,6 L7,3 z" fill="#FF7A2F" />
              </marker>
            </defs>
            {[
              { label: "Kingdom", ex: "Highest Category (Plantae / Animalia)", y: 18, w: 410, note: "Broadest" },
              { label: "Phylum / Division", ex: "Chordata (Animals) / Angiospermae (Plants)", y: 64, w: 370, note: "Division = Plants" },
              { label: "Class", ex: "Mammalia / Dicotyledonae", y: 110, w: 330, note: "Related Orders" },
              { label: "Order", ex: "Primata / Sapindales", y: 156, w: 290, note: "Related Families" },
              { label: "Family", ex: "Hominidae / Anacardiaceae", y: 202, w: 250, note: "Related Genera" },
              { label: "Genus", ex: "Homo / Mangifera", y: 248, w: 210, note: "Related Species" },
              { label: "Species", ex: "Basic Unit (sapiens / indica)", y: 294, w: 170, note: "Basic Unit" },
            ].map((item, i) => {
              const x = (680 - item.w) / 2;
              const isBase = i === 6;
              return (
                <g key={item.label}>
                  <rect
                    x={x}
                    y={item.y}
                    width={item.w}
                    height={36}
                    rx={8}
                    fill={isBase ? "#FF5A00" : i % 2 === 0 ? "#242933" : "#2D3340"}
                    stroke={isBase ? "#FFFFFF" : "#FF7A2F"}
                    strokeWidth="1.5"
                  />
                  <text
                    x={340}
                    y={item.y + 15}
                    textAnchor="middle"
                    fill="#FFFFFF"
                    fontSize="12"
                    fontWeight="700"
                  >
                    {item.label}
                  </text>
                  <text
                    x={340}
                    y={item.y + 29}
                    textAnchor="middle"
                    fill={isBase ? "#FFF1E8" : "#FFA66B"}
                    fontSize="9.5"
                  >
                    {item.ex}
                  </text>
                  {/* Right-side callout label */}
                  <line
                    x1={x + item.w + 4}
                    y1={item.y + 18}
                    x2={x + item.w + 26}
                    y2={item.y + 18}
                    stroke="#FF7A2F"
                    strokeWidth="1.2"
                    strokeDasharray="3 2"
                  />
                  <text
                    x={x + item.w + 30}
                    y={item.y + 22}
                    fill="#D1D5DB"
                    fontSize="9.5"
                  >
                    {item.note}
                  </text>
                </g>
              );
            })}
            <line x1="56" y1="312" x2="56" y2="34" stroke="#FF7A2F" strokeWidth="2.5" markerEnd="url(#arrowTax)" />
            <text x="68" y="166" fill="#FF7A2F" fontSize="11" fontWeight="700">
              Common Characters
            </text>
            <text x="68" y="182" fill="#D1D5DB" fontSize="10">
              Decreases ↑
            </text>
          </svg>
        );

      case "binomial_nomenclature":
        return (
          <svg viewBox="0 0 660 230" style={{ width: "100%", height: "auto", maxHeight: 230 }}>
            <rect x="20" y="16" width="620" height="196" rx="12" fill="#20242C" stroke="#FF5A00" strokeWidth="1.8" />
            <text x="330" y="46" textAnchor="middle" fill="#FF7A2F" fontSize="14.5" fontWeight="700">
              Binomial Nomenclature — Carolus Linnaeus (ICBN / ICZN)
            </text>
            <rect x="80" y="72" width="190" height="58" rx="9" fill="#FF5A00" />
            <text x="175" y="99" textAnchor="middle" fill="#FFFFFF" fontSize="18" fontStyle="italic" fontWeight="700">
              Mangifera
            </text>
            <text x="175" y="119" textAnchor="middle" fill="#FFF1E8" fontSize="10.5" fontWeight="600">
              1. Genus (Capital First Letter)
            </text>

            <rect x="290" y="72" width="190" height="58" rx="9" fill="#2B313D" stroke="#FF7A2F" strokeWidth="1.6" />
            <text x="385" y="99" textAnchor="middle" fill="#FFFFFF" fontSize="18" fontStyle="italic" fontWeight="700">
              indica
            </text>
            <text x="385" y="119" textAnchor="middle" fill="#FFA66B" fontSize="10.5" fontWeight="600">
              2. Specific Epithet (lowercase)
            </text>

            <rect x="498" y="72" width="105" height="58" rx="9" fill="#2B313D" stroke="#FFFFFF" strokeWidth="1.2" />
            <text x="550" y="99" textAnchor="middle" fill="#FF7A2F" fontSize="16" fontWeight="700">
              Linn.
            </text>
            <text x="550" y="119" textAnchor="middle" fill="#D1D5DB" fontSize="10">
              3. Author Citation
            </text>

            <text x="330" y="162" textAnchor="middle" fill="#FFFFFF" fontSize="11.5">
              • Latinized origin  • Printed in Italics  • Underlined separately when handwritten
            </text>
            <text x="330" y="184" textAnchor="middle" fill="#FFA66B" fontSize="10.5">
              Example: Mangifera indica Linn. (Mango) | Homo sapiens (Human)
            </text>
          </svg>
        );

      case "living_characteristics_flowchart":
        return (
          <svg viewBox="0 0 660 250" style={{ width: "100%", height: "auto", maxHeight: 250 }}>
            <rect x="200" y="14" width="260" height="42" rx="8" fill="#FF5A00" />
            <text x="330" y="40" textAnchor="middle" fill="#FFFFFF" fontSize="13.5" fontWeight="700">
              Characteristics of Living Organisms
            </text>
            {[
              { x: 18, title: "Growth", sub: "Increase in mass & number (Non-defining)", defining: false },
              { x: 144, title: "Reproduction", sub: "Mules, sterile bees don't reproduce (Non-defining)", defining: false },
              { x: 270, title: "Metabolism", sub: "Sum of all chemical reactions (Defining)", defining: true },
              { x: 396, title: "Cellular Org.", sub: "Body made of cells (Defining)", defining: true },
              { x: 522, title: "Consciousness", sub: "Sensing & responding (Most obvious defining)", defining: true },
            ].map((box) => (
              <g key={box.title}>
                <line x1="330" y1="56" x2={box.x + 58} y2="96" stroke="#FF7A2F" strokeWidth="1.6" />
                <rect
                  x={box.x}
                  y="96"
                  width="116"
                  height="126"
                  rx="8"
                  fill={box.defining ? "rgba(255, 90, 0, 0.16)" : "rgba(255, 255, 255, 0.06)"}
                  stroke={box.defining ? "#FF5A00" : "#9CA3AF"}
                  strokeWidth="1.8"
                />
                <text x={box.x + 58} y="122" textAnchor="middle" fill="#FFFFFF" fontSize="11.5" fontWeight="700">
                  {box.title}
                </text>
                <text
                  x={box.x + 58}
                  y="144"
                  textAnchor="middle"
                  fill={box.defining ? "#FF7A2F" : "#D1D5DB"}
                  fontSize="9.2"
                  fontWeight="700"
                >
                  {box.defining ? "✓ DEFINING" : "✗ NON-DEFINING"}
                </text>
                <foreignObject x={box.x + 6} y="152" width="104" height="62">
                  <div style={{ fontSize: "9.5px", textAlign: "center", color: "#E5E7EB", lineHeight: 1.3 }}>
                    {box.sub}
                  </div>
                </foreignObject>
              </g>
            ))}
          </svg>
        );

      case "chloroplast_structure":
        return (
          <svg viewBox="0 0 640 280" style={{ width: "100%", height: "auto", maxHeight: 280 }}>
            <ellipse cx="320" cy="145" rx="230" ry="105" fill="#20242C" stroke="#FF5A00" strokeWidth="3.5" />
            <ellipse cx="320" cy="145" rx="216" ry="92" fill="#262B35" stroke="#FF7A2F" strokeWidth="2" />
            {[200, 320, 440].map((cx) => (
              <g key={cx}>
                {[115, 130, 145, 160].map((cy) => (
                  <rect key={cy} x={cx - 28} y={cy} width="56" height="10" rx="4" fill="#FF5A00" stroke="#FFFFFF" strokeWidth="0.8" />
                ))}
              </g>
            ))}
            <line x1="228" y1="135" x2="292" y2="135" stroke="#FFA66B" strokeWidth="4" />
            <line x1="348" y1="150" x2="412" y2="150" stroke="#FFA66B" strokeWidth="4" />
            <text x="80" y="55" fill="#FFFFFF" fontSize="11.5" fontWeight="700">Outer Membrane</text>
            <line x1="165" y1="52" x2="200" y2="75" stroke="#FF7A2F" strokeWidth="1.5" />
            <text x="480" y="55" fill="#FFFFFF" fontSize="11.5" fontWeight="700">Inner Membrane</text>
            <line x1="475" y1="52" x2="435" y2="78" stroke="#FF7A2F" strokeWidth="1.5" />
            <text x="320" y="95" textAnchor="middle" fill="#FFA66B" fontSize="11.5" fontWeight="700">
              Granum (Stack of Thylakoids)
            </text>
            <text x="320" y="215" textAnchor="middle" fill="#FFFFFF" fontSize="11.5" fontWeight="700">
              Stroma (Site of Calvin Cycle / Dark Reaction)
            </text>
          </svg>
        );

      case "photosynthesis_light_dark_reaction":
      default:
        return (
          <svg viewBox="0 0 640 240" style={{ width: "100%", height: "auto", maxHeight: 240 }}>
            <defs>
              <marker id="arrowP" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
                <path d="M0,0 L0,6 L7,3 z" fill="#FF7A2F" />
              </marker>
            </defs>
            <rect x="40" y="45" width="210" height="145" rx="12" fill="rgba(255, 90, 0, 0.14)" stroke="#FF5A00" strokeWidth="2.2" />
            <text x="145" y="75" textAnchor="middle" fill="#FF7A2F" fontSize="13.5" fontWeight="700">
              Light Reaction
            </text>
            <text x="145" y="98" textAnchor="middle" fill="#D1D5DB" fontSize="11">
              (Thylakoid Membrane)
            </text>
            <text x="145" y="130" textAnchor="middle" fill="#FFFFFF" fontSize="11.5">
              • Photolysis of H₂O → O₂
            </text>
            <text x="145" y="152" textAnchor="middle" fill="#FFFFFF" fontSize="11.5">
              • Produces ATP &amp; NADPH
            </text>

            <line x1="255" y1="100" x2="380" y2="100" stroke="#FF7A2F" strokeWidth="2.5" markerEnd="url(#arrowP)" />
            <text x="318" y="90" textAnchor="middle" fill="#FFA66B" fontSize="11" fontWeight="700">
              ATP + NADPH
            </text>

            <line x1="380" y1="145" x2="255" y2="145" stroke="#D1D5DB" strokeWidth="2" markerEnd="url(#arrowP)" />
            <text x="318" y="164" textAnchor="middle" fill="#D1D5DB" fontSize="10.5">
              ADP + NADP⁺
            </text>

            <rect x="390" y="45" width="210" height="145" rx="12" fill="rgba(255, 255, 255, 0.06)" stroke="#FFFFFF" strokeWidth="2" />
            <text x="495" y="75" textAnchor="middle" fill="#FF7A2F" fontSize="13.5" fontWeight="700">
              Calvin Cycle (Dark)
            </text>
            <text x="495" y="98" textAnchor="middle" fill="#D1D5DB" fontSize="11">
              (Chloroplast Stroma)
            </text>
            <text x="495" y="130" textAnchor="middle" fill="#FFFFFF" fontSize="11.5">
              • CO₂ Fixation (RuBisCO)
            </text>
            <text x="495" y="152" textAnchor="middle" fill="#FFFFFF" fontSize="11.5">
              • Synthesizes Sugar (C₆H₁₂O₆)
            </text>
          </svg>
        );
    }
  };

  return (
    <div
      style={{
        background: "#1C2027",
        border: isActive ? "2px solid #FF5A00" : "1.5px solid rgba(255, 90, 0, 0.45)",
        borderRadius: "12px",
        padding: "16px",
        position: "relative",
        display: "flex",
        flexDirection: "column",
        gap: "14px",
      }}
    >
      {blobSrc && (
        <div
          style={{
            background: "#FFFFFF",
            borderRadius: "10px",
            padding: "10px",
            border: "1.5px solid #FF5A00",
            textAlign: "center",
          }}
        >
          <div style={{ fontSize: "0.74rem", fontWeight: 700, color: "#FF5A00", marginBottom: "6px" }}>
            EXTRACTED FIGURE FROM TRAINED STUDY MATERIAL
          </div>
          <img
            src={blobSrc}
            alt={caption || "Trained Biology Diagram"}
            style={{ maxWidth: "100%", maxHeight: "280px", objectFit: "contain", borderRadius: "6px" }}
          />
        </div>
      )}
      <div style={{ position: "relative" }}>
        {renderSvg()}
        {annotations.map((ann, idx) => (
          <div
            key={idx}
            title={ann.description || ann.label}
            style={{
              position: "absolute",
              left: `${ann.x}%`,
              top: `${ann.y}%`,
              transform: "translate(-50%, -50%)",
              background: "#FF5A00",
              color: "#FFFFFF",
              fontSize: "0.72rem",
              fontWeight: 600,
              padding: "2px 8px",
              borderRadius: "999px",
              pointerEvents: "none",
            }}
          >
            {ann.label}
          </div>
        ))}
      </div>
      {caption && (
        <div
          style={{
            marginTop: "10px",
            textAlign: "center",
            fontSize: "0.84rem",
            color: "#FFA66B",
            fontStyle: "italic",
          }}
        >
          {caption}
        </div>
      )}
    </div>
  );
}
