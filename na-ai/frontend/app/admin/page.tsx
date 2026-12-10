"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  LayoutDashboard,
  BookOpen,
  Layers,
  FileUp,
  Youtube,
  Library,
  Cpu,
  FlaskConical,
  CheckCircle,
  History,
  Settings,
  Sliders,
  LogOut,
  RefreshCw,
  Trash2,
} from "lucide-react";
import styles from "@/styles/admin.module.css";
import { apiFetch, clearAuthSession, getStoredUser } from "@/services/api";
import type {
  AcademicClass,
  Chapter,
  KnowledgeSource,
  ProcessingJob,
  StructuredLesson,
  Subject,
  TrainingLog,
} from "@/types/naai";
import DigitalWhiteboard from "@/components/whiteboard/DigitalWhiteboard";
import NaLogo from "@/components/common/NaLogo";

type TabId =
  | "overview"
  | "subjects"
  | "classes"
  | "chapters"
  | "upload_pdf"
  | "upload_youtube"
  | "library"
  | "jobs"
  | "playground"
  | "publish"
  | "history"
  | "ai_config"
  | "settings";

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: React.ReactNode }> = [
  { id: "overview", label: "Overview", icon: <LayoutDashboard size={16} /> },
  { id: "subjects", label: "Subject Management", icon: <BookOpen size={16} /> },
  { id: "classes", label: "Class Management", icon: <Layers size={16} /> },
  { id: "chapters", label: "Chapter Management", icon: <Layers size={16} /> },
  { id: "upload_pdf", label: "PDF Knowledge Upload", icon: <FileUp size={16} /> },
  { id: "upload_youtube", label: "YouTube Video Upload", icon: <Youtube size={16} /> },
  { id: "library", label: "Knowledge Library", icon: <Library size={16} /> },
  { id: "jobs", label: "Processing Jobs", icon: <Cpu size={16} /> },
  { id: "playground", label: "AI Testing Playground", icon: <FlaskConical size={16} /> },
  { id: "publish", label: "Publish Knowledge", icon: <CheckCircle size={16} /> },
  { id: "history", label: "Training History", icon: <History size={16} /> },
  { id: "ai_config", label: "AI Configuration", icon: <Sliders size={16} /> },
  { id: "settings", label: "Admin Settings", icon: <Settings size={16} /> },
];

export default function AdminPage() {
  const router = useRouter();
  const [tab, setTab] = useState<TabId>("overview");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [overview, setOverview] = useState<Record<string, number>>({});
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [classes, setClasses] = useState<AcademicClass[]>([]);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [sources, setSources] = useState<KnowledgeSource[]>([]);
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [logs, setLogs] = useState<TrainingLog[]>([]);
  const [settingsMap, setSettingsMap] = useState<Record<string, Record<string, unknown>>>({});
  const [searchTerm, setSearchTerm] = useState("");

  // PDF Upload Form
  const [pdfSubjectId, setPdfSubjectId] = useState(1);
  const [pdfClassId, setPdfClassId] = useState(1);
  const [pdfChapterId, setPdfChapterId] = useState(1);
  const [pdfTitle, setPdfTitle] = useState("");
  const [pdfDesc, setPdfDesc] = useState("");
  const [pdfPageRange, setPdfPageRange] = useState("");
  const [pdfTags, setPdfTags] = useState("biology, ncert");
  const [pdfFile, setPdfFile] = useState<File | null>(null);

  // YouTube Upload Form
  const [ytUrl, setYtUrl] = useState("");
  const [ytTitle, setYtTitle] = useState("");
  const [ytDesc, setYtDesc] = useState("");

  // New Class / Chapter
  const [newClassName, setNewClassName] = useState("");
  const [newChapterNum, setNewChapterNum] = useState(1);
  const [newChapterName, setNewChapterName] = useState("");

  // AI Testing Playground
  const [testQuestion, setTestQuestion] = useState("");
  const [testMode, setTestMode] = useState<"learn" | "doubt" | "revision">("doubt");
  const [testIncludeUnpub, setTestIncludeUnpub] = useState(true);
  const [testLoading, setTestLoading] = useState(false);
  const [testResult, setTestResult] = useState<{
    lesson: StructuredLesson;
    validation_warnings: string[];
    retrieved_sources: Array<{
      chunk_id: number;
      source_id: number;
      source_title: string;
      citation_label: string;
      vector_score: number;
      fts_score: number;
      combined_score: number;
      excerpt: string;
    }>;
  } | null>(null);

  useEffect(() => {
    const u = getStoredUser();
    if (!u) {
      router.replace("/login");
      return;
    }
    if (u.role !== "admin") {
      router.replace("/student");
      return;
    }
    refreshAll();
  }, [router]);

  async function refreshAll() {
    try {
      const [ov, subjs, cls, chs, srcs, jbs, lgs, stgs] = await Promise.all([
        apiFetch<Record<string, number>>("/admin/overview"),
        apiFetch<Subject[]>("/admin/subjects"),
        apiFetch<AcademicClass[]>("/admin/classes"),
        apiFetch<Chapter[]>("/admin/chapters"),
        apiFetch<KnowledgeSource[]>("/admin/sources"),
        apiFetch<ProcessingJob[]>("/admin/jobs"),
        apiFetch<TrainingLog[]>("/admin/training-logs"),
        apiFetch<Record<string, Record<string, unknown>>>("/admin/settings"),
      ]);
      setOverview(ov);
      setSubjects(subjs);
      setClasses(cls);
      setChapters(chs);
      setSources(srcs);
      setJobs(jbs);
      setLogs(lgs);
      setSettingsMap(stgs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin data");
    }
  }

  async function toggleSubject(s: Subject) {
    await apiFetch(`/admin/subjects/${s.id}`, {
      method: "PUT",
      body: JSON.stringify({ is_enabled: !s.is_enabled }),
    });
    setMessage(`Updated ${s.name} status.`);
    refreshAll();
  }

  async function handlePdfUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!pdfFile) return;
    setError(null);
    setMessage(null);
    const fd = new FormData();
    fd.append("subject_id", String(pdfSubjectId));
    fd.append("class_id", String(pdfClassId));
    fd.append("chapter_id", String(pdfChapterId));
    fd.append("title", pdfTitle);
    fd.append("description", pdfDesc);
    fd.append("page_range", pdfPageRange);
    fd.append("tags", pdfTags);
    fd.append("file", pdfFile);

    try {
      await apiFetch("/admin/sources/pdf", { method: "POST", body: fd });
      setMessage("PDF uploaded and queued for extraction & embedding.");
      setPdfTitle("");
      setPdfDesc("");
      setPdfPageRange("");
      setPdfFile(null);
      refreshAll();
      setTab("jobs");
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF upload failed");
    }
  }

  async function handleYouTubeUpload(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await apiFetch("/admin/sources/youtube", {
        method: "POST",
        body: JSON.stringify({
          subject_id: pdfSubjectId,
          class_id: pdfClassId,
          chapter_id: pdfChapterId,
          youtube_url: ytUrl,
          title: ytTitle || undefined,
          description: ytDesc || undefined,
          tags: ["youtube", "biology"],
        }),
      });
      setMessage("YouTube video queued for transcript extraction & indexing.");
      setYtUrl("");
      setYtTitle("");
      setYtDesc("");
      refreshAll();
      setTab("jobs");
    } catch (err) {
      setError(err instanceof Error ? err.message : "YouTube upload failed");
    }
  }

  async function sourceAction(id: number, action: "publish" | "unpublish" | "reprocess") {
    setError(null);
    setMessage(null);
    try {
      await apiFetch(`/admin/sources/${id}/${action}`, { method: "POST" });
      setMessage(`Source #${id} ${action} triggered.`);
      refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${action} source #${id}`);
    }
  }

  async function deleteSource(id: number) {
    await apiFetch(`/admin/sources/${id}`, { method: "DELETE" });
    setMessage(`Source #${id} deleted and chunks deactivated.`);
    refreshAll();
  }

  async function runPlaygroundTest(e: React.FormEvent) {
    e.preventDefault();
    setTestLoading(true);
    setError(null);
    try {
      const res = await apiFetch<typeof testResult>("/admin/ai-test", {
        method: "POST",
        body: JSON.stringify({
          subject_id: pdfSubjectId,
          class_id: pdfClassId,
          chapter_id: pdfChapterId,
          question: testQuestion,
          mode: testMode,
          include_unpublished: testIncludeUnpub,
        }),
      });
      setTestResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI test failed");
    } finally {
      setTestLoading(false);
    }
  }

  const filteredSources = sources.filter((s) =>
    s.title.toLowerCase().includes(searchTerm.toLowerCase())
  );

  return (
    <div className={styles.adminLayout}>
      {/* Sidebar */}
      <aside className={styles.sidebar}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px", padding: "8px 6px 14px", borderBottom: "1px solid #F2DFD3", marginBottom: "6px" }}>
          <NaLogo size={36} />
          <div>
            <div style={{ fontSize: "0.68rem", color: "#FF5A00", fontWeight: 700 }}>INDRAPRASTHA NEET ACADEMY</div>
            <div style={{ fontSize: "1.25rem", fontWeight: 700, color: "#1A1D23" }}>NA</div>
          </div>
        </div>

        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            className={`${styles.navBtn} ${tab === item.id ? styles.navBtnActive : ""}`}
            onClick={() => setTab(item.id)}
          >
            {item.icon} {item.label}
          </button>
        ))}

        <div style={{ marginTop: "auto", paddingTop: "12px", borderTop: "1px solid rgba(255,255,255,0.14)" }}>
          <button className={styles.navBtn} onClick={() => router.push("/student")}>
            Student View
          </button>
          <button
            className={styles.navBtn}
            onClick={() => {
              clearAuthSession();
              router.push("/login");
            }}
          >
            <LogOut size={16} /> Logout
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className={styles.main}>
        <header className={styles.header}>
          <h2 style={{ fontSize: "1.2rem" }}>
            {NAV_ITEMS.find((n) => n.id === tab)?.label}
          </h2>
          <button className="btn btn-outline" onClick={refreshAll}>
            <RefreshCw size={15} /> Refresh
          </button>
        </header>

        <section className={styles.content}>
          {message && (
            <div className="badge-success" style={{ padding: "10px 14px", borderRadius: "8px", marginBottom: "14px" }}>
              {message}
            </div>
          )}
          {error && (
            <div className="badge-danger" style={{ padding: "10px 14px", borderRadius: "8px", marginBottom: "14px" }}>
              {error}
            </div>
          )}

          {tab === "overview" && (
            <div className={styles.statsGrid}>
              {[
                { label: "Total Sources", val: overview.total_sources ?? 0 },
                { label: "Published Sources", val: overview.published_sources ?? 0 },
                { label: "Active Indexed Chunks", val: overview.active_chunks ?? 0 },
                { label: "Pending Review", val: overview.pending_review ?? 0 },
                { label: "Enabled Subjects", val: overview.enabled_subjects ?? 1 },
                { label: "Failed Jobs", val: overview.failed_jobs ?? 0 },
              ].map((st) => (
                <div key={st.label} className={styles.statCard}>
                  <div style={{ fontSize: "0.82rem", color: "#5a667d" }}>{st.label}</div>
                  <div style={{ fontSize: "1.75rem", fontWeight: 700, color: "#002350", marginTop: "4px" }}>
                    {st.val}
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "subjects" && (
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Subject</th>
                    <th>Slug</th>
                    <th>Description</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {subjects.map((s) => (
                    <tr key={s.id}>
                      <td><strong>{s.name}</strong></td>
                      <td>{s.slug}</td>
                      <td>{s.description}</td>
                      <td>
                        <span className={`badge ${s.is_enabled ? "badge-success" : "badge-warning"}`}>
                          {s.is_enabled ? "Enabled" : "Disabled (Future)"}
                        </span>
                      </td>
                      <td>
                        <button className="btn btn-outline" onClick={() => toggleSubject(s)}>
                          {s.is_enabled ? "Disable" : "Enable"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {tab === "classes" && (
            <div className="card">
              <h3 style={{ marginBottom: "12px" }}>Add Academic Class</h3>
              <div style={{ display: "flex", gap: "10px", marginBottom: "18px" }}>
                <input
                  className="form-control"
                  placeholder="e.g. NEET Dropper Batch"
                  value={newClassName}
                  onChange={(e) => setNewClassName(e.target.value)}
                />
                <button
                  className="btn btn-primary"
                  onClick={async () => {
                    await apiFetch("/admin/classes", {
                      method: "POST",
                      body: JSON.stringify({ subject_id: pdfSubjectId, name: newClassName }),
                    });
                    setNewClassName("");
                    refreshAll();
                  }}
                >
                  Add Class
                </button>
              </div>
              <ul style={{ paddingLeft: "20px" }}>
                {classes.map((c) => (
                  <li key={c.id} style={{ marginBottom: "6px" }}>
                    <strong>{c.name}</strong> — {c.description}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {tab === "chapters" && (
            <div className="card">
              <h3 style={{ marginBottom: "12px" }}>Add Chapter</h3>
              <div style={{ display: "flex", gap: "10px", marginBottom: "18px", flexWrap: "wrap" }}>
                <input
                  className="form-control"
                  style={{ width: "100px" }}
                  type="number"
                  value={newChapterNum}
                  onChange={(e) => setNewChapterNum(Number(e.target.value))}
                />
                <input
                  className="form-control"
                  style={{ flex: 1 }}
                  placeholder="Chapter Name"
                  value={newChapterName}
                  onChange={(e) => setNewChapterName(e.target.value)}
                />
                <button
                  className="btn btn-primary"
                  onClick={async () => {
                    await apiFetch("/admin/chapters", {
                      method: "POST",
                      body: JSON.stringify({
                        subject_id: pdfSubjectId,
                        class_id: pdfClassId,
                        chapter_number: newChapterNum,
                        name: newChapterName,
                      }),
                    });
                    setNewChapterName("");
                    refreshAll();
                  }}
                >
                  Add Chapter
                </button>
              </div>
              <ul style={{ paddingLeft: "20px" }}>
                {chapters.map((ch) => (
                  <li key={ch.id} style={{ marginBottom: "6px" }}>
                    <strong>Chapter {ch.chapter_number}: {ch.name}</strong>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {tab === "upload_pdf" && (
            <form className="card" style={{ maxWidth: "680px" }} onSubmit={handlePdfUpload}>
              <h3 style={{ marginBottom: "14px" }}>Upload Biology PDF Textbook / Notes</h3>
              <div className="form-group">
                <label className="form-label">Subject</label>
                <select className="form-control" value={pdfSubjectId} onChange={(e) => setPdfSubjectId(Number(e.target.value))}>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Class</label>
                <select className="form-control" value={pdfClassId} onChange={(e) => setPdfClassId(Number(e.target.value))}>
                  {classes.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Chapter</label>
                <select className="form-control" value={pdfChapterId} onChange={(e) => setPdfChapterId(Number(e.target.value))}>
                  {chapters.map((ch) => (
                    <option key={ch.id} value={ch.id}>Ch {ch.chapter_number}: {ch.name}</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Document Title</label>
                <input className="form-control" required value={pdfTitle} onChange={(e) => setPdfTitle(e.target.value)} placeholder="e.g. Botany Allen Module — Chapter 1" />
              </div>
              <div className="form-group">
                <label className="form-label">Page Range (Optional — e.g. 1-35 for Chapter 1 only)</label>
                <input className="form-control" value={pdfPageRange} onChange={(e) => setPdfPageRange(e.target.value)} placeholder="e.g. 1-35 (leave blank for full PDF)" />
              </div>
              <div className="form-group">
                <label className="form-label">Description</label>
                <textarea className="form-control" rows={2} value={pdfDesc} onChange={(e) => setPdfDesc(e.target.value)} />
              </div>
              <div className="form-group">
                <label className="form-label">Tags</label>
                <input className="form-control" value={pdfTags} onChange={(e) => setPdfTags(e.target.value)} />
              </div>
              <div className="form-group">
                <label className="form-label">PDF File</label>
                <input type="file" accept="application/pdf" required onChange={(e) => setPdfFile(e.target.files?.[0] || null)} />
              </div>
              <button type="submit" className="btn btn-primary">Upload &amp; Process PDF</button>
            </form>
          )}

          {tab === "upload_youtube" && (
            <form className="card" style={{ maxWidth: "680px" }} onSubmit={handleYouTubeUpload}>
              <h3 style={{ marginBottom: "14px" }}>Add YouTube Educational Video</h3>
              <div className="form-group">
                <label className="form-label">Chapter</label>
                <select className="form-control" value={pdfChapterId} onChange={(e) => setPdfChapterId(Number(e.target.value))}>
                  {chapters.map((ch) => (
                    <option key={ch.id} value={ch.id}>Ch {ch.chapter_number}: {ch.name}</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">YouTube URL (Standard, /live/, /shorts/, or youtu.be)</label>
                <input
                  className="form-control"
                  required
                  value={ytUrl}
                  onChange={(e) => setYtUrl(e.target.value)}
                  placeholder="https://www.youtube.com/live/Iqjkt_mNgOM"
                />
              </div>
              <div className="form-group">
                <label className="form-label">Custom Title (Optional — auto-detected if blank)</label>
                <input className="form-control" value={ytTitle} onChange={(e) => setYtTitle(e.target.value)} />
              </div>
              <div className="form-group">
                <label className="form-label">Description</label>
                <textarea className="form-control" rows={2} value={ytDesc} onChange={(e) => setYtDesc(e.target.value)} />
              </div>
              <button type="submit" className="btn btn-primary">Fetch Transcript &amp; Index</button>
            </form>
          )}

          {(tab === "library" || tab === "publish") && (
            <div>
              <div style={{ marginBottom: "14px", display: "flex", gap: "10px" }}>
                <input
                  className="form-control"
                  style={{ maxWidth: "360px" }}
                  placeholder="Search knowledge sources..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                />
              </div>
              <div className={styles.tableWrap}>
                <table className={styles.table}>
                  <thead>
                    <tr>
                      <th>Title</th>
                      <th>Type</th>
                      <th>Version</th>
                      <th>Status</th>
                      <th>Published</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredSources
                      .filter((s) => (tab === "publish" ? !s.is_published : true))
                      .map((s) => (
                        <tr key={s.id}>
                          <td><strong>{s.title}</strong></td>
                          <td>{s.source_type.toUpperCase()}</td>
                          <td>v{s.current_version_number}</td>
                          <td><span className="badge badge-navy">{s.processing_status}</span></td>
                          <td>
                            <span className={`badge ${s.is_published ? "badge-success" : "badge-warning"}`}>
                              {s.is_published ? "Published" : "Unpublished"}
                            </span>
                          </td>
                          <td style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                            {!s.is_published ? (
                              <button className="btn btn-primary" style={{ padding: "5px 10px" }} onClick={() => sourceAction(s.id, "publish")}>
                                Publish
                              </button>
                            ) : (
                              <button className="btn btn-outline" style={{ padding: "5px 10px" }} onClick={() => sourceAction(s.id, "unpublish")}>
                                Unpublish
                              </button>
                            )}
                            <button className="btn btn-outline" style={{ padding: "5px 10px" }} onClick={() => sourceAction(s.id, "reprocess")}>
                              Reprocess
                            </button>
                            <button className="btn btn-danger" style={{ padding: "5px 10px" }} onClick={() => deleteSource(s.id)}>
                              <Trash2 size={14} />
                            </button>
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "jobs" && (
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Job ID</th>
                    <th>Source ID</th>
                    <th>Type</th>
                    <th>Status</th>
                    <th>Progress</th>
                    <th>Error / Stats</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.map((j) => (
                    <tr key={j.id}>
                      <td>#{j.id}</td>
                      <td>#{j.source_id}</td>
                      <td>{j.job_type}</td>
                      <td><span className="badge badge-navy">{j.status}</span></td>
                      <td>{j.progress_percent}%</td>
                      <td style={{ color: j.error_message ? "#b42318" : "#5a667d", fontSize: "0.82rem" }}>
                        {j.error_message || JSON.stringify(j.stats_json)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {tab === "playground" && (
            <div>
              <form className="card" style={{ marginBottom: "18px" }} onSubmit={runPlaygroundTest}>
                <h3 style={{ marginBottom: "12px" }}>Admin AI Testing Playground</h3>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "10px", marginBottom: "12px" }}>
                  <select className="form-control" value={pdfSubjectId} onChange={(e) => setPdfSubjectId(Number(e.target.value))}>
                    {subjects.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                  <select className="form-control" value={pdfChapterId} onChange={(e) => setPdfChapterId(Number(e.target.value))}>
                    {chapters.map((ch) => <option key={ch.id} value={ch.id}>Ch {ch.chapter_number}: {ch.name}</option>)}
                  </select>
                  <select className="form-control" value={testMode} onChange={(e) => setTestMode(e.target.value as "learn" | "doubt" | "revision")}>
                    <option value="learn">Learn Mode</option>
                    <option value="doubt">Doubt Mode</option>
                    <option value="revision">Revision Mode</option>
                  </select>
                  <label style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "0.86rem" }}>
                    <input type="checkbox" checked={testIncludeUnpub} onChange={(e) => setTestIncludeUnpub(e.target.checked)} />
                    Include Unpublished (Pre-publish Test)
                  </label>
                </div>
                <div style={{ display: "flex", gap: "10px" }}>
                  <input
                    className="form-control"
                    required
                    value={testQuestion}
                    onChange={(e) => setTestQuestion(e.target.value)}
                    placeholder="Test a grounded question or an out-of-scope question (e.g., Quantum Gravity)..."
                  />
                  <button type="submit" className="btn btn-primary" disabled={testLoading}>
                    {testLoading ? "Testing..." : "Run Test"}
                  </button>
                </div>
              </form>

              {testResult && (
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1.4fr", gap: "18px" }}>
                  <div className="card">
                    <h4 style={{ marginBottom: "10px" }}>
                      Retrieved Sources ({testResult.retrieved_sources.length})
                    </h4>
                    {testResult.retrieved_sources.map((rs) => (
                      <div key={rs.chunk_id} style={{ padding: "10px", borderBottom: "1px solid #dfe5ef", fontSize: "0.84rem" }}>
                        <strong>{rs.citation_label}</strong>
                        <div style={{ color: "#5a667d", margin: "3px 0" }}>
                          Combined: {rs.combined_score} (Vec: {rs.vector_score}, FTS: {rs.fts_score})
                        </div>
                        <p>{rs.excerpt}...</p>
                      </div>
                    ))}
                  </div>
                  <div>
                    <DigitalWhiteboard
                      lesson={testResult.lesson}
                      visibleCount={testResult.lesson.blocks.length}
                      activeBlockIndex={0}
                      activeWordIndex={-1}
                      showCitations={true}
                    />
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === "history" && (
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Source</th>
                    <th>Stage</th>
                    <th>Level</th>
                    <th>Message</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((l) => (
                    <tr key={l.id}>
                      <td style={{ fontSize: "0.78rem" }}>{new Date(l.created_at).toLocaleString()}</td>
                      <td>#{l.source_id}</td>
                      <td>{l.stage}</td>
                      <td><span className={`badge ${l.level === "ERROR" ? "badge-danger" : "badge-navy"}`}>{l.level}</span></td>
                      <td>{l.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {(tab === "ai_config" || tab === "settings") && (
            <div className="card" style={{ maxWidth: "720px" }}>
              <h3 style={{ marginBottom: "12px" }}>
                {tab === "ai_config" ? "AI & RAG Configuration" : "Academy Settings"}
              </h3>
              <pre style={{ background: "#f5f7fa", padding: "14px", borderRadius: "8px", overflowX: "auto", fontSize: "0.85rem" }}>
                {JSON.stringify(
                  tab === "ai_config" ? settingsMap.ai_configuration : settingsMap.academy_profile,
                  null,
                  2
                )}
              </pre>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

