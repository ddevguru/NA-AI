"use client";

import React from "react";
import { BookOpen, Sparkles, CheckCircle2, AlertCircle, Pin } from "lucide-react";
import type { StructuredLesson, WhiteboardBlock } from "@/types/naai";
import BiologySvgDiagrams from "@/components/diagrams/BiologySvgDiagrams";
import NaLogo from "@/components/common/NaLogo";

interface Props {
  lesson: StructuredLesson;
  visibleCount: number;
  activeBlockIndex: number;
  activeWordIndex: number;
  onSelectBlock?: (index: number) => void;
  showCitations?: boolean;
}

const BOARD_NOTES = [
  { bg: "rgba(255, 90, 0, 0.12)", border: "#FF5A00", badgeBg: "#FF5A00", label: "CONCEPT" },
  { bg: "rgba(255, 255, 255, 0.06)", border: "#FF7A2F", badgeBg: "#EA580C", label: "KEY FACTS" },
  { bg: "rgba(255, 122, 47, 0.10)", border: "#FFA66B", badgeBg: "#FF5A00", label: "NEET PRACTICE" },
  { bg: "rgba(255, 255, 255, 0.08)", border: "#FFFFFF", badgeBg: "#FF5A00", label: "SUMMARY" },
];

export default function DigitalWhiteboard({
  lesson,
  visibleCount,
  activeBlockIndex,
  activeWordIndex,
  onSelectBlock,
  showCitations = false,
}: Props) {
  const visibleBlocks = lesson.blocks.slice(0, visibleCount);

  const renderListSynced = (items: string[], isActive: boolean, narrationText: string, ordered: boolean) => {
    const narWords = narrationText.split(/\s+/).filter(Boolean);
    const allItemWords = items.map((it) => it.split(/\s+/).filter(Boolean));
    const totalWords = allItemWords.reduce((acc, w) => acc + w.length, 0) || 1;
    // Subtract any unspoken-on-board intro prefix (e.g. "Let us note these important points...")
    const prefixOffset = Math.max(0, narWords.length - totalWords);
    const adjustedWordIdx = activeWordIndex - prefixOffset;
    const globalTargetIdx =
      isActive && adjustedWordIdx >= 0
        ? Math.min(totalWords - 1, Math.floor((adjustedWordIdx / Math.max(1, narWords.length - prefixOffset)) * totalWords))
        : -1;

    let cursor = 0;
    const ListTag = ordered ? "ol" : "ul";
    return (
      <ListTag
        style={{
          paddingLeft: "20px",
          display: "flex",
          flexDirection: "column",
          gap: "10px",
          color: "#FFFFFF",
          maxWidth: "100%",
          whiteSpace: "normal",
          overflowWrap: "anywhere",
          wordBreak: "break-word",
        }}
      >
        {allItemWords.map((words, itemIdx) => {
          const itemStart = cursor;
          cursor += words.length;
          return (
            <li
              key={itemIdx}
              style={{
                fontSize: "0.96rem",
                lineHeight: 1.65,
                whiteSpace: "normal",
                overflowWrap: "anywhere",
                wordBreak: "break-word",
              }}
            >
              {words.map((w, wIdx) => {
                const absIdx = itemStart + wIdx;
                const isWordActive = globalTargetIdx >= 0 && absIdx === globalTargetIdx;
                const isWordPassed = globalTargetIdx >= 0 && absIdx < globalTargetIdx;
                return (
                  <React.Fragment key={wIdx}>
                    <span
                      style={{
                        backgroundColor: isWordActive
                          ? "#FF5A00"
                          : isWordPassed
                          ? "rgba(255, 90, 0, 0.25)"
                          : "transparent",
                        color: isWordActive ? "#FFFFFF" : isWordPassed ? "#FFD2B8" : "#FFFFFF",
                        fontWeight: isWordActive ? 700 : "inherit",
                        borderRadius: "4px",
                        padding: isWordActive ? "1px 4px" : "0",
                        display: "inline",
                      }}
                    >
                      {w}
                    </span>{" "}
                  </React.Fragment>
                );
              })}
            </li>
          );
        })}
      </ListTag>
    );
  };

  const renderSyncedText = (text: string, isActive: boolean, narrationText: string) => {
    if (!isActive || activeWordIndex < 0) {
      return <>{text}</>;
    }
    const narWords = narrationText.split(/\s+/).filter(Boolean);
    const textWords = text.split(/\s+/).filter(Boolean);
    const prefixOffset = Math.max(0, narWords.length - textWords.length);
    const adjustedIdx = activeWordIndex - prefixOffset;
    if (adjustedIdx < 0) {
      return <>{text}</>;
    }
    const ratio = adjustedIdx / Math.max(1, narWords.length - prefixOffset);
    const mappedIdx = Math.min(textWords.length - 1, Math.floor(ratio * textWords.length));

    return (
      <span style={{ whiteSpace: "normal", overflowWrap: "anywhere", wordBreak: "break-word" }}>
        {textWords.map((w, idx) => (
          <React.Fragment key={idx}>
            <span
              style={{
                backgroundColor:
                  idx === mappedIdx
                    ? "#FF5A00"
                    : idx < mappedIdx
                    ? "rgba(255, 90, 0, 0.25)"
                    : "transparent",
                color: idx === mappedIdx ? "#FFFFFF" : idx < mappedIdx ? "#FFD2B8" : "#FFFFFF",
                fontWeight: idx === mappedIdx ? 700 : "inherit",
                borderRadius: "4px",
                padding: idx === mappedIdx ? "1px 4px" : "0",
                display: "inline",
                transition: "background-color 0.1s ease",
              }}
            >
              {w}
            </span>{" "}
          </React.Fragment>
        ))}
      </span>
    );
  };

  const renderStickyNote = (
    themeIdx: number,
    title: string | undefined,
    children: React.ReactNode
  ) => {
    const theme = BOARD_NOTES[themeIdx % BOARD_NOTES.length];
    return (
      <div
        style={{
          background: theme.bg,
          border: `1.5px solid ${theme.border}`,
          borderRadius: "12px",
          padding: "20px 20px 16px",
          position: "relative",
          boxShadow: "0 6px 18px rgba(0, 0, 0, 0.35)",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: "-11px",
            left: "20px",
            background: theme.badgeBg,
            color: "#FFFFFF",
            borderRadius: "999px",
            padding: "2px 12px",
            fontSize: "0.72rem",
            fontWeight: 700,
            letterSpacing: "0.03em",
            display: "inline-flex",
            alignItems: "center",
            gap: "5px",
          }}
        >
          <Pin size={11} /> {title || theme.label}
        </div>
        <div
          style={{
            marginTop: "6px",
            color: "#FFFFFF",
            maxWidth: "100%",
            whiteSpace: "normal",
            overflowWrap: "anywhere",
            wordBreak: "break-word",
          }}
        >
          {children}
        </div>
      </div>
    );
  };

  const renderBlockBody = (block: WhiteboardBlock, idx: number, isActive: boolean) => {
    switch (block.type) {
      case "heading":
        return (
          <h2
            style={{
              fontSize: "1.45rem",
              color: "#FF7A2F",
              borderBottom: "2px solid #FF5A00",
              paddingBottom: "8px",
            }}
          >
            {renderSyncedText(block.content || block.title || "", isActive, block.narration)}
          </h2>
        );

      case "subheading":
        return <h3 style={{ fontSize: "1.15rem", color: "#FFA66B" }}>{block.content || block.title}</h3>;

      case "definition":
        return renderStickyNote(
          0,
          block.title || "CORE CONCEPT",
          <p style={{ fontSize: "0.97rem", lineHeight: 1.65, color: "#FFFFFF" }}>
            {renderSyncedText(block.content || "", isActive, block.narration)}
          </p>
        );

      case "important_point":
        if (lesson.missing_info) {
          return (
            <div
              style={{
                background: "rgba(255, 90, 0, 0.16)",
                border: "1.5px solid #FF5A00",
                padding: "14px 16px",
                borderRadius: "10px",
                display: "flex",
                gap: "10px",
                color: "#FFFFFF",
              }}
            >
              <AlertCircle size={20} color="#FF7A2F" style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                {block.title && <div style={{ fontWeight: 700, color: "#FF7A2F" }}>{block.title}</div>}
                <p style={{ color: "#FFFFFF" }}>{block.content}</p>
              </div>
            </div>
          );
        }
        return renderStickyNote(
          2,
          block.title || "IMPORTANT POINT",
          <div style={{ display: "flex", gap: "8px", alignItems: "flex-start" }}>
            <Sparkles size={18} color="#FF7A2F" style={{ flexShrink: 0, marginTop: 3 }} />
            <p style={{ fontSize: "0.95rem", lineHeight: 1.6, color: "#FFFFFF" }}>
              {renderSyncedText(block.content || "", isActive, block.narration)}
            </p>
          </div>
        );

      case "bullet_list":
        return renderStickyNote(
          1,
          block.title || "KEY EXPLANATION",
          renderListSynced(block.items || [], isActive, block.narration, false)
        );

      case "numbered_steps":
        return renderStickyNote(
          2,
          block.title || "PRACTICE & EXPLANATION",
          renderListSynced(block.items || [], isActive, block.narration, true)
        );

      case "diagram":
      case "diagram_label":
        return (
          <div>
            {block.title && <h4 style={{ marginBottom: "8px", color: "#FF7A2F" }}>{block.title}</h4>}
            <BiologySvgDiagrams
              diagramId={block.diagram_id}
              diagramImageUrl={block.diagram_image_url}
              caption={block.diagram_caption || block.content}
              annotations={block.diagram_annotations}
              isActive={isActive}
            />
          </div>
        );

      case "flowchart":
        return (
          <div>
            {block.title && <h4 style={{ marginBottom: "8px", color: "#FF7A2F" }}>{block.title}</h4>}
            <div style={{ display: "flex", flexWrap: "wrap", gap: "10px", alignItems: "center" }}>
              {(block.flowchart_nodes || []).map((node, i) => (
                <React.Fragment key={i}>
                  <div
                    style={{
                      background: "rgba(255, 255, 255, 0.07)",
                      border: "1.5px solid #FF5A00",
                      borderRadius: "10px",
                      padding: "10px 14px",
                      minWidth: "150px",
                      flex: "1 1 160px",
                    }}
                  >
                    <div style={{ fontWeight: 700, color: "#FF7A2F", fontSize: "0.86rem" }}>
                      {node.step ? `${node.step}. ` : ""}
                      {node.label}
                    </div>
                    {node.detail && (
                      <div style={{ fontSize: "0.82rem", color: "#E5E7EB", marginTop: "3px" }}>
                        {node.detail}
                      </div>
                    )}
                  </div>
                  {i < (block.flowchart_nodes?.length || 0) - 1 && (
                    <span style={{ fontWeight: 700, color: "#FF5A00", fontSize: "1.2rem" }}>→</span>
                  )}
                </React.Fragment>
              ))}
            </div>
          </div>
        );

      case "comparison_table":
        return (
          <div style={{ overflowX: "auto" }}>
            {block.title && <h4 style={{ marginBottom: "8px", color: "#FF7A2F" }}>{block.title}</h4>}
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.9rem", color: "#FFFFFF" }}>
              <thead>
                <tr style={{ background: "#FF5A00", color: "#FFFFFF" }}>
                  {(block.table_headers || []).map((h, i) => (
                    <th key={i} style={{ padding: "8px 12px", textAlign: "left" }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(block.table_rows || []).map((row, rIdx) => (
                  <tr
                    key={rIdx}
                    style={{
                      borderBottom: "1px solid rgba(255,255,255,0.14)",
                      background: rIdx % 2 ? "rgba(255,255,255,0.04)" : "transparent",
                    }}
                  >
                    {row.map((cell, cIdx) => (
                      <td key={cIdx} style={{ padding: "8px 12px" }}>{cell}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );

      case "equation":
        return (
          <div
            style={{
              background: "rgba(255, 90, 0, 0.16)",
              border: "1.5px solid #FF5A00",
              color: "#FFFFFF",
              padding: "14px 18px",
              borderRadius: "8px",
              textAlign: "center",
              fontFamily: "monospace",
              fontSize: "1.05rem",
            }}
          >
            {block.content}
          </div>
        );

      case "summary":
        return renderStickyNote(
          3,
          "QUICK SUMMARY",
          <div style={{ display: "flex", gap: "8px", alignItems: "flex-start" }}>
            <CheckCircle2 size={18} color="#FF7A2F" style={{ flexShrink: 0, marginTop: 3 }} />
            <p style={{ fontSize: "0.95rem", lineHeight: 1.6, color: "#FFFFFF" }}>
              {renderSyncedText(block.content || "", isActive, block.narration)}
            </p>
          </div>
        );

      default:
        return renderStickyNote(
          idx,
          block.title,
          <p style={{ fontSize: "0.96rem", lineHeight: 1.65, color: "#FFFFFF" }}>
            {renderSyncedText(block.content || "", isActive, block.narration)}
          </p>
        );
    }
  };

  return (
    /* Wood-framed dark blackboard matching user's uploaded design */
    <div
      style={{
        background: "linear-gradient(135deg, #D99B52 0%, #B87333 45%, #E6B373 100%)",
        padding: "10px",
        borderRadius: "14px",
        boxShadow: "0 12px 32px rgba(0, 0, 0, 0.22)",
      }}
    >
      <div
        style={{
          background: "#16191E",
          borderRadius: "8px",
          padding: "22px 24px",
          minHeight: "430px",
          position: "relative",
          overflow: "hidden",
          boxShadow: "inset 0 0 40px rgba(0, 0, 0, 0.55)",
        }}
      >
        {/* Subtle centered NA watermark */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            pointerEvents: "none",
          }}
        >
          <NaLogo size={170} variant="watermark" />
        </div>

        {/* Top bar inside board: NA Orange Logo + Mode/Chapter + Step count */}
        <div
          style={{
            position: "relative",
            zIndex: 1,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
            marginBottom: "20px",
            paddingBottom: "12px",
            borderBottom: "1px solid rgba(255, 255, 255, 0.14)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
            <NaLogo size={38} />
            <div>
              <span
                style={{
                  background: "#FF5A00",
                  color: "#FFFFFF",
                  fontSize: "0.72rem",
                  fontWeight: 700,
                  padding: "3px 10px",
                  borderRadius: "999px",
                  marginRight: "8px",
                }}
              >
                {lesson.subject} • {lesson.mode.toUpperCase()}
              </span>
              <span style={{ fontSize: "0.82rem", color: "#D1D5DB" }}>{lesson.chapter}</span>
            </div>
          </div>

          <div style={{ fontSize: "0.8rem", color: "#FFA66B", fontWeight: 600 }}>
            Note {visibleBlocks.length} / {lesson.blocks.length}
          </div>
        </div>

        {/* Board Content */}
        <div style={{ position: "relative", zIndex: 1, display: "flex", flexDirection: "column", gap: "20px" }}>
          {visibleBlocks.map((block, idx) => {
            const isActive = idx === activeBlockIndex;
            return (
              <div
                key={block.id}
                onClick={() => onSelectBlock?.(idx)}
                className="animate-block"
                style={{
                  padding: "6px",
                  borderRadius: "12px",
                  outline: isActive ? "2px solid #FF5A00" : "none",
                  cursor: onSelectBlock ? "pointer" : "default",
                  transition: "all 0.2s ease",
                }}
              >
                {renderBlockBody(block, idx, isActive)}

                {showCitations && block.source_refs && block.source_refs.length > 0 && (
                  <div style={{ marginTop: "8px", display: "flex", flexWrap: "wrap", gap: "6px" }}>
                    {block.source_refs.map((ref, rIdx) => (
                      <span
                        key={rIdx}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "4px",
                          fontSize: "0.74rem",
                          color: "#FFA66B",
                          background: "rgba(255, 90, 0, 0.14)",
                          border: "1px solid rgba(255, 90, 0, 0.35)",
                          padding: "2px 8px",
                          borderRadius: "999px",
                        }}
                      >
                        <BookOpen size={12} /> {ref.citation_label}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
