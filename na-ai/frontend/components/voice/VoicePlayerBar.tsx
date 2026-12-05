"use client";

import React, { useEffect, useRef, useState } from "react";
import { Play, Pause, RotateCcw, Volume2 } from "lucide-react";
import type { WhiteboardBlock } from "@/types/naai";
import { getAudioStreamUrl, getAuthToken } from "@/services/api";

interface Props {
  blocks: WhiteboardBlock[];
  activeBlockIndex: number;
  onActiveBlockChange: (idx: number) => void;
  onRevealUpTo: (count: number) => void;
  onActiveWordChange: (wordIdx: number) => void;
}

export default function VoicePlayerBar({
  blocks,
  activeBlockIndex,
  onActiveBlockChange,
  onRevealUpTo,
  onActiveWordChange,
}: Props) {
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeed] = useState(1.05);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const timerRef = useRef<NodeJS.Timeout | null>(null);
  const blobUrlRef = useRef<string | null>(null);

  const cleanupTimersAndAudio = () => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (blobUrlRef.current) {
      URL.revokeObjectURL(blobUrlRef.current);
      blobUrlRef.current = null;
    }
  };

  useEffect(() => {
    return () => cleanupTimersAndAudio();
  }, []);

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = speed;
    }
  }, [speed]);

  const advanceNext = (currentIdx: number) => {
    if (currentIdx + 1 < blocks.length) {
      const nextIdx = currentIdx + 1;
      onRevealUpTo(nextIdx + 1);
      onActiveBlockChange(nextIdx);
      onActiveWordChange(-1);
      playBlock(nextIdx);
    } else {
      setIsPlaying(false);
      onActiveWordChange(-1);
    }
  };

  const playBlock = async (idx: number) => {
    cleanupTimersAndAudio();
    const block = blocks[idx];
    if (!block) return;

    onRevealUpTo(idx + 1);
    onActiveBlockChange(idx);
    setIsPlaying(true);

    const words = (block.narration || "").split(/\s+/).filter(Boolean);

    if (block.audio_segment_id) {
      try {
        const token = getAuthToken();
        const res = await fetch(getAudioStreamUrl(block.audio_segment_id), {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (!res.ok) throw new Error("Audio fetch failed");
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        blobUrlRef.current = url;

        const audio = new Audio(url);
        audio.playbackRate = speed;
        audioRef.current = audio;

        // Character-weighted cumulative progress locked to REAL audio.duration!
        const totalChars = words.reduce((acc, w) => acc + w.length + 1, 0) || 1;
        const wordBoundaries: number[] = [];
        let accChars = 0;
        for (const w of words) {
          accChars += w.length + 1;
          wordBoundaries.push(accChars / totalChars);
        }

        const syncLoop = () => {
          if (!audioRef.current || audioRef.current.paused || audioRef.current.ended) return;
          const dur = audioRef.current.duration;
          if (dur && isFinite(dur) && dur > 0 && words.length > 0) {
            const ratio = Math.min(0.999, Math.max(0, audioRef.current.currentTime / dur));
            const wIdx = wordBoundaries.findIndex((b) => ratio <= b);
            onActiveWordChange(wIdx >= 0 ? wIdx : words.length - 1);
          }
          rafRef.current = requestAnimationFrame(syncLoop);
        };

        audio.onplay = () => {
          rafRef.current = requestAnimationFrame(syncLoop);
        };

        audio.onended = () => {
          if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
          advanceNext(idx);
        };

        await audio.play();
        return;
      } catch {
        // Fallback to browser Indian English SpeechSynthesis
      }
    }

    // Browser Indian English SpeechSynthesis (en-IN) with word-boundary sync
    if (typeof window !== "undefined" && "speechSynthesis" in window && block.narration) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(block.narration);
      utter.lang = "en-IN";
      utter.rate = speed;
      const voices = window.speechSynthesis.getVoices();
      const indianVoice =
        voices.find((v) => v.lang.toLowerCase().includes("en-in")) ||
        voices.find((v) => v.name.toLowerCase().includes("india")) ||
        voices.find((v) => v.lang.toLowerCase().startsWith("en"));
      if (indianVoice) utter.voice = indianVoice;
      utter.onboundary = (ev) => {
        if (ev.name === "word") {
          const prefix = block.narration.slice(0, ev.charIndex).trim();
          const wIdx = prefix ? prefix.split(/\s+/).length : 0;
          onActiveWordChange(wIdx);
        }
      };
      utter.onend = () => advanceNext(idx);
      utter.onerror = () => advanceNext(idx);
      window.speechSynthesis.speak(utter);
      return;
    }

    // Final timed progression fallback
    const totalMs = Math.max(2000, ((block.duration_estimate || 4) * 1000) / speed);
    const stepMs = words.length > 0 ? totalMs / words.length : totalMs;
    let wIdx = 0;
    onActiveWordChange(0);

    timerRef.current = setInterval(() => {
      wIdx += 1;
      if (wIdx >= Math.max(1, words.length)) {
        cleanupTimersAndAudio();
        advanceNext(idx);
      } else {
        onActiveWordChange(wIdx);
      }
    }, stepMs);
  };

  const handlePlayPause = () => {
    if (isPlaying) {
      if (audioRef.current) {
        audioRef.current.pause();
      }
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      setIsPlaying(false);
    } else {
      if (audioRef.current && audioRef.current.paused && audioRef.current.currentTime > 0) {
        audioRef.current.play();
        setIsPlaying(true);
      } else {
        playBlock(activeBlockIndex);
      }
    }
  };

  const handleReplayAll = () => {
    onRevealUpTo(1);
    onActiveBlockChange(0);
    onActiveWordChange(-1);
    playBlock(0);
  };

  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        flexWrap: "wrap",
        gap: "12px",
        background: "#FFFFFF",
        color: "#1A1D23",
        border: "1.5px solid #FF5A00",
        padding: "10px 16px",
        borderRadius: "12px",
        marginBottom: "14px",
        boxShadow: "0 4px 14px rgba(255, 90, 0, 0.10)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
        <Volume2 size={20} color="#FF5A00" />
        <div>
          <div style={{ fontSize: "0.88rem", fontWeight: 700, color: "#1A1D23" }}>
            Indian English Voice Narration
          </div>
          <div style={{ fontSize: "0.75rem", color: "#5F6672" }}>
            Step {activeBlockIndex + 1} of {blocks.length}
          </div>
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
        <button className="btn btn-primary" onClick={handlePlayPause} style={{ padding: "7px 14px" }}>
          {isPlaying ? <Pause size={16} /> : <Play size={16} />}
          {isPlaying ? "Pause" : "Play / Resume"}
        </button>

        <button
          className="btn btn-outline"
          onClick={handleReplayAll}
          style={{ padding: "7px 12px" }}
        >
          <RotateCcw size={15} /> Replay
        </button>

        <button
          className="btn btn-outline"
          onClick={() => onRevealUpTo(blocks.length)}
          style={{ padding: "7px 12px" }}
        >
          Show All
        </button>

        <select
          value={speed}
          onChange={(e) => setSpeed(Number(e.target.value))}
          style={{
            padding: "7px 10px",
            borderRadius: "8px",
            border: "1px solid #F2DFD3",
            background: "#FFF8F4",
            color: "#1A1D23",
            fontSize: "0.85rem",
            fontWeight: 600,
          }}
        >
          <option value={0.85}>0.85x</option>
          <option value={1.0}>1.0x</option>
          <option value={1.05}>1.05x</option>
          <option value={1.25}>1.25x</option>
          <option value={1.5}>1.5x</option>
        </select>
      </div>
    </div>
  );
}
