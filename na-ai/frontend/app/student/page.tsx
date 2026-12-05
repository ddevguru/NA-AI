"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Mic,
  MicOff,
  Send,
  Plus,
  Trash2,
  LogOut,
  GraduationCap,
  Star,
  ImagePlus,
  Menu,
} from "lucide-react";
import styles from "@/styles/student.module.css";
import { apiFetch, clearAuthSession, getStoredUser } from "@/services/api";
import type {
  AcademicClass,
  Chapter,
  ConversationMessage,
  ConversationSummary,
  StructuredLesson,
  Subject,
  User,
} from "@/types/naai";
import DigitalWhiteboard from "@/components/whiteboard/DigitalWhiteboard";
import VoicePlayerBar from "@/components/voice/VoicePlayerBar";
import NaLogo from "@/components/common/NaLogo";

export default function StudentPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [classes, setClasses] = useState<AcademicClass[]>([]);
  const [chapters, setChapters] = useState<Chapter[]>([]);

  const [selectedSubjectId, setSelectedSubjectId] = useState<number>(1);
  const [selectedClassId, setSelectedClassId] = useState<number | undefined>(undefined);
  const [selectedChapterId, setSelectedChapterId] = useState<number | undefined>(undefined);
  const [mode, setMode] = useState<"learn" | "doubt" | "revision">("learn");

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [activeLesson, setActiveLesson] = useState<StructuredLesson | null>(null);

  // Whiteboard & Voice Sync State
  const [visibleCount, setVisibleCount] = useState(1);
  const [activeBlockIndex, setActiveBlockIndex] = useState(0);
  const [activeWordIndex, setActiveWordIndex] = useState(-1);

  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Voice recording (Browser Web Speech API — 100% local/no external API key)
  const [recording, setRecording] = useState(false);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Feedback
  const [feedbackSent, setFeedbackSent] = useState(false);

  useEffect(() => {
    const stored = getStoredUser();
    if (!stored) {
      router.replace("/login");
      return;
    }
    setUser(stored);
    loadInitialData();
  }, [router]);

  async function loadInitialData() {
    try {
      const [subjs, convs] = await Promise.all([
        apiFetch<Subject[]>("/student/curriculum/subjects"),
        apiFetch<ConversationSummary[]>("/student/conversations"),
      ]);
      setSubjects(subjs);
      setConversations(convs);
      if (subjs.length > 0) {
        const bio = subjs.find((s) => s.slug === "biology") || subjs[0];
        setSelectedSubjectId(bio.id);
        await loadClassesAndChapters(bio.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load curriculum");
    }
  }

  async function loadClassesAndChapters(subjectId: number) {
    const [clsList, chList] = await Promise.all([
      apiFetch<AcademicClass[]>(`/student/curriculum/classes?subject_id=${subjectId}`),
      apiFetch<Chapter[]>(`/student/curriculum/chapters?subject_id=${subjectId}`),
    ]);
    setClasses(clsList);
    setChapters(chList);
    if (clsList.length > 0) setSelectedClassId(clsList[0].id);
  }

  async function openConversation(convId: number) {
    try {
      const data = await apiFetch<{
        id: number;
        mode: "learn" | "doubt" | "revision";
        messages: ConversationMessage[];
      }>(`/student/conversations/${convId}`);
      setActiveConvId(convId);
      setMode(data.mode);
      setMessages(data.messages);
      const lastWithLesson = [...data.messages].reverse().find((m) => m.lesson);
      if (lastWithLesson?.lesson) {
        setActiveLesson(lastWithLesson.lesson);
        setVisibleCount(lastWithLesson.lesson.blocks.length);
        setActiveBlockIndex(0);
        setActiveWordIndex(-1);
      } else {
        setActiveLesson(null);
      }
      setFeedbackSent(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load conversation");
    }
  }

  async function handleDeleteConversation(convId: number, e: React.MouseEvent) {
    e.stopPropagation();
    await apiFetch(`/student/conversations/${convId}`, { method: "DELETE" });
    setConversations((prev) => prev.filter((c) => c.id !== convId));
    if (activeConvId === convId) {
      startNewConversation();
    }
  }

  function startNewConversation() {
    setActiveConvId(null);
    setMessages([]);
    setActiveLesson(null);
    setVisibleCount(1);
    setActiveBlockIndex(0);
    setActiveWordIndex(-1);
    setFeedbackSent(false);
    setError(null);
  }

  async function handleSendQuestion(e?: React.FormEvent, overrideQ?: string) {
    e?.preventDefault();
    const q = (overrideQ ?? question).trim();
    if (!q || loading) return;

    setLoading(true);
    setError(null);
    setFeedbackSent(false);
    try {
      const resp = await apiFetch<{
        conversation_id: number;
        conversation_title: string;
        lesson: StructuredLesson;
      }>("/student/chat", {
        method: "POST",
        body: JSON.stringify({
          conversation_id: activeConvId,
          subject_id: selectedSubjectId,
          class_id: selectedClassId,
          chapter_id: selectedChapterId,
          mode,
          question: q,
        }),
      });
      setActiveConvId(resp.conversation_id);
      setActiveLesson(resp.lesson);
      // Gradually reveal starting from block 1 as voice plays!
      setVisibleCount(1);
      setActiveBlockIndex(0);
      setActiveWordIndex(-1);
      setQuestion("");

      const convs = await apiFetch<ConversationSummary[]>("/student/conversations");
      setConversations(convs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate lesson");
    } finally {
      setLoading(false);
    }
  }

  async function toggleVoiceRecording() {
    if (recording) {
      recognitionRef.current?.stop();
      setRecording(false);
      return;
    }
    const win = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
      webkitSpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
    };
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) {
      setError("Speech recognition is not supported in this browser. Please type your Biology question.");
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = "en-IN";
      rec.interimResults = false;
      rec.onresult = (ev) => {
        const transcript = ev.results?.[0]?.[0]?.transcript || "";
        if (transcript) setQuestion((prev) => (prev ? `${prev} ${transcript}` : transcript));
      };
      rec.onerror = () => setRecording(false);
      rec.onend = () => setRecording(false);
      recognitionRef.current = rec;
      rec.start();
      setRecording(true);
    } catch {
      setError("Microphone access denied or unavailable.");
      setRecording(false);
    }
  }

  async function handleImageUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || loading) return;

    setLoading(true);
    setError(null);
    setFeedbackSent(false);
    try {
      const form = new FormData();
      form.append("image", file);
      form.append("subject_id", String(selectedSubjectId));
      if (selectedClassId) form.append("class_id", String(selectedClassId));
      if (selectedChapterId) form.append("chapter_id", String(selectedChapterId));
      form.append("mode", mode);
      if (activeConvId) form.append("conversation_id", String(activeConvId));

      const resp = await apiFetch<{
        conversation_id: number;
        conversation_title: string;
        extracted_question: string;
        lesson: StructuredLesson;
      }>("/student/image-question", {
        method: "POST",
        body: form,
      });

      setActiveConvId(resp.conversation_id);
      setActiveLesson(resp.lesson);
      setVisibleCount(1);
      setActiveBlockIndex(0);
      setActiveWordIndex(-1);

      const convs = await apiFetch<ConversationSummary[]>("/student/conversations");
      setConversations(convs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not process question image");
    } finally {
      setLoading(false);
    }
  }

  async function sendFeedback(rating: number) {
    if (!activeLesson?.id) return;
    await apiFetch("/student/feedback", {
      method: "POST",
      body: JSON.stringify({
        lesson_id: activeLesson.id,
        rating,
        is_helpful: rating >= 4,
      }),
    });
    setFeedbackSent(true);
  }

  return (
    <div className={styles.layout}>
      {/* Left Sidebar */}
      <aside className={`${styles.sidebar} ${mobileMenuOpen ? "" : styles.sidebarCollapsed}`}>
        <div className={styles.brand}>
          <NaLogo size={38} />
          <div>
            <div className={styles.brandTag}>INDRAPRASTHA NEET ACADEMY</div>
            <h1 className={styles.brandTitle}>NA</h1>
          </div>
        </div>

        <button className="btn btn-primary" onClick={startNewConversation} style={{ width: "100%" }}>
          <Plus size={16} /> New Biology Lesson
        </button>

        <div>
          <div style={{ fontSize: "0.74rem", color: "#FF5A00", marginBottom: "6px", fontWeight: 700 }}>
            TEACHING MODE
          </div>
          <div className={styles.modeGrid}>
            {(["learn", "doubt", "revision"] as const).map((m) => (
              <button
                key={m}
                className={`${styles.modeBtn} ${mode === m ? styles.modeBtnActive : ""}`}
                onClick={() => setMode(m)}
              >
                {m.charAt(0).toUpperCase() + m.slice(1)}
              </button>
            ))}
          </div>
        </div>

        <div>
          <div style={{ fontSize: "0.74rem", color: "#FF5A00", marginBottom: "6px", fontWeight: 700 }}>
            SUBJECT &amp; CHAPTER
          </div>
          <select
            className="form-control"
            style={{ marginBottom: "8px", fontSize: "0.85rem" }}
            value={selectedSubjectId}
            onChange={(e) => {
              const id = Number(e.target.value);
              setSelectedSubjectId(id);
              loadClassesAndChapters(id);
            }}
          >
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>

          <select
            className="form-control"
            style={{ marginBottom: "8px", fontSize: "0.85rem" }}
            value={selectedClassId || ""}
            onChange={(e) => setSelectedClassId(e.target.value ? Number(e.target.value) : undefined)}
          >
            <option value="">All Classes</option>
            {classes.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            className="form-control"
            style={{ fontSize: "0.85rem" }}
            value={selectedChapterId || ""}
            onChange={(e) => setSelectedChapterId(e.target.value ? Number(e.target.value) : undefined)}
          >
            <option value="">All Chapters</option>
            {chapters.map((ch) => (
              <option key={ch.id} value={ch.id}>
                Ch {ch.chapter_number}: {ch.name}
              </option>
            ))}
          </select>
        </div>

        <div style={{ fontSize: "0.74rem", color: "#FF5A00", fontWeight: 700 }}>
          LESSON HISTORY
        </div>
        <div className={styles.historyList}>
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`${styles.historyItem} ${activeConvId === c.id ? styles.historyItemActive : ""}`}
              onClick={() => openConversation(c.id)}
            >
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {c.title}
              </span>
              <Trash2
                size={14}
                onClick={(e) => handleDeleteConversation(c.id, e)}
                style={{ flexShrink: 0, opacity: 0.75 }}
              />
            </div>
          ))}
        </div>
      </aside>

      {/* Main Whiteboard Area */}
      <main className={styles.mainArea}>
        <header className={styles.topBar}>
          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <button
              type="button"
              className={`btn btn-outline ${styles.mobileMenuBtn}`}
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              style={{ padding: "6px 10px" }}
            >
              <Menu size={18} />
            </button>
            <GraduationCap size={22} color="#FF5A00" />
            <div>
              <div style={{ fontWeight: 700, color: "#1A1D23", fontSize: "1rem" }}>
                {activeLesson ? activeLesson.lesson_title : "Ask a Biology Question"}
              </div>
              <div style={{ fontSize: "0.78rem", color: "#5F6672" }}>
                Grounded in Indraprastha NEET Academy Biology material
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
            {user?.role === "admin" && (
              <button className="btn btn-outline" onClick={() => router.push("/admin")}>
                Admin Panel
              </button>
            )}
            <span style={{ fontSize: "0.85rem", color: "#5a667d" }}>{user?.full_name}</span>
            <button
              className="btn btn-outline"
              onClick={() => {
                clearAuthSession();
                router.push("/login");
              }}
            >
              <LogOut size={15} /> Logout
            </button>
          </div>
        </header>

        <section className={styles.workspace}>
          {error && (
            <div
              style={{
                background: "#fef3f2",
                border: "1px solid #fecdca",
                color: "#b42318",
                padding: "12px 16px",
                borderRadius: "8px",
                marginBottom: "16px",
              }}
            >
              {error}
            </div>
          )}

          {loading && (
            <div className="card" style={{ textAlign: "center", padding: "36px" }}>
              <h3 style={{ marginBottom: "6px" }}>Preparing Your Digital Whiteboard...</h3>
              <p style={{ color: "#5a667d", fontSize: "0.9rem" }}>
                Searching approved Biology sources, validating facts, and generating AI voice narration.
              </p>
            </div>
          )}

          {!loading && activeLesson && (
            <>
              <VoicePlayerBar
                blocks={activeLesson.blocks}
                activeBlockIndex={activeBlockIndex}
                onActiveBlockChange={setActiveBlockIndex}
                onRevealUpTo={setVisibleCount}
                onActiveWordChange={setActiveWordIndex}
              />

              <DigitalWhiteboard
                lesson={activeLesson}
                visibleCount={visibleCount}
                activeBlockIndex={activeBlockIndex}
                activeWordIndex={activeWordIndex}
                onSelectBlock={(idx) => {
                  setActiveBlockIndex(idx);
                  setVisibleCount((prev) => Math.max(prev, idx + 1));
                }}
              />

              {activeLesson.id && (
                <div
                  className="card"
                  style={{
                    marginTop: "16px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "14px 20px",
                  }}
                >
                  <span style={{ fontSize: "0.88rem", fontWeight: 600, color: "#002350" }}>
                    {feedbackSent ? "Thank you for your feedback!" : "Was this Biology lesson helpful?"}
                  </span>
                  {!feedbackSent && (
                    <div style={{ display: "flex", gap: "6px" }}>
                      {[1, 2, 3, 4, 5].map((r) => (
                        <button
                          key={r}
                          className="btn btn-outline"
                          style={{ padding: "5px 10px" }}
                          onClick={() => sendFeedback(r)}
                        >
                          <Star size={14} color="#D2AE39" /> {r}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </>
          )}

          {!loading && !activeLesson && (
            <div className="card" style={{ maxWidth: "760px", margin: "24px auto", padding: "32px" }}>
              <span className="badge badge-navy" style={{ marginBottom: "10px" }}>
                BIOLOGY • DIGITAL WHITEBOARD + VOICE
              </span>
              <h2 style={{ fontSize: "1.6rem", marginBottom: "8px" }}>
                Welcome to NA, {user?.full_name?.split(" ")[0] || "Student"}
              </h2>
              <p style={{ color: "#5a667d", marginBottom: "20px" }}>
                Select a teaching mode (Learn, Doubt, or Revision) and ask any question from your
                Indraprastha NEET Academy Biology curriculum.
              </p>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "10px" }}>
                {[
                  "What is living? Explain the defining features.",
                  "Explain binomial nomenclature with rules and examples.",
                  "Explain the taxonomic hierarchy from Species to Kingdom.",
                ].map((prompt) => (
                  <button
                    key={prompt}
                    className="btn btn-outline"
                    style={{ justifyContent: "flex-start", textAlign: "left", padding: "12px" }}
                    onClick={() => handleSendQuestion(undefined, prompt)}
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>

        {/* Bottom Input Bar */}
        <form className={styles.inputBar} onSubmit={(e) => handleSendQuestion(e)}>
          <input
            ref={imageInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            style={{ display: "none" }}
            onChange={handleImageUpload}
          />
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => imageInputRef.current?.click()}
            disabled={loading}
            title="Upload a photo/screenshot of a Biology question"
          >
            <ImagePlus size={18} />
          </button>

          <button
            type="button"
            className={`btn ${recording ? "btn-danger" : "btn-outline"}`}
            onClick={toggleVoiceRecording}
            title="Speak your Biology question"
          >
            {recording ? <MicOff size={18} /> : <Mic size={18} />}
          </button>

          <input
            className="form-control"
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a Biology question or upload a question image..."
          />

          <button type="submit" className="btn btn-primary" disabled={loading || !question.trim()}>
            <Send size={16} /> Ask NA
          </button>
        </form>
      </main>
    </div>
  );
}

