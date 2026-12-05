"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, setAuthSession } from "@/services/api";
import type { User } from "@/types/naai";
import NaLogo from "@/components/common/NaLogo";

interface TokenResp {
  access_token: string;
  token_type: string;
  user: User;
}

export default function LoginPage() {
  const router = useRouter();
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const endpoint = isRegister ? "/auth/register" : "/auth/login";
      const body = isRegister ? { email, full_name: fullName, password } : { email, password };
      const data = await apiFetch<TokenResp>(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setAuthSession(data.access_token, data.user);
      if (data.user.role === "admin") {
        router.push("/admin");
      } else {
        router.push("/student");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "24px",
        background: "linear-gradient(135deg, #FFF8F4 0%, #FFFFFF 55%, #FFE8D9 100%)",
      }}
    >
      <div
        className="card"
        style={{
          width: "100%",
          maxWidth: "430px",
          padding: "32px",
          borderTop: "5px solid #FF5A00",
        }}
      >
        <div style={{ textAlign: "center", marginBottom: "24px" }}>
          <div style={{ display: "flex", justifyContent: "center", marginBottom: "10px" }}>
            <NaLogo size={54} />
          </div>
          <div
            style={{
              display: "inline-block",
              padding: "4px 12px",
              borderRadius: "999px",
              background: "#FFF1E8",
              color: "#FF5A00",
              fontWeight: 700,
              fontSize: "0.75rem",
              letterSpacing: "0.04em",
              marginBottom: "8px",
            }}
          >
            INDRAPRASTHA NEET ACADEMY
          </div>
          <h1 style={{ fontSize: "1.75rem", marginBottom: "4px", color: "#1A1D23" }}>NA</h1>
          <p style={{ color: "#5F6672", fontSize: "0.9rem" }}>
            {isRegister ? "Create your NEET Student account" : "Biology Study Platform"}
          </p>
        </div>

        {error && (
          <div
            style={{
              background: "#fef3f2",
              border: "1px solid #fecdca",
              color: "#b42318",
              padding: "10px 12px",
              borderRadius: "6px",
              fontSize: "0.86rem",
              marginBottom: "14px",
            }}
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          {isRegister && (
            <div className="form-group">
              <label className="form-label">Full Name</label>
              <input
                className="form-control"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Ananya Verma"
              />
            </div>
          )}

          <div className="form-group">
            <label className="form-label">Email Address</label>
            <input
              className="form-control"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="student@indraprasthaneet.ac.in"
            />
          </div>

          <div className="form-group">
            <label className="form-label">Password</label>
            <input
              className="form-control"
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: "100%", marginTop: "6px", padding: "11px" }}
            disabled={loading}
          >
            {loading ? "Signing in..." : isRegister ? "Register Student Account" : "Sign In to NA"}
          </button>
        </form>

        <div style={{ textAlign: "center", marginTop: "18px", fontSize: "0.86rem", color: "#5a667d" }}>
          {isRegister ? "Already have an account?" : "New NEET student?"}{" "}
          <button
            type="button"
            onClick={() => {
              setIsRegister(!isRegister);
              setError(null);
            }}
            style={{
              background: "none",
              border: "none",
              color: "#002350",
              fontWeight: 700,
              textDecoration: "underline",
            }}
          >
            {isRegister ? "Sign In" : "Register here"}
          </button>
        </div>

        {!isRegister && (
          <div
            style={{
              marginTop: "18px",
              paddingTop: "14px",
              borderTop: "1px solid #dfe5ef",
              display: "flex",
              flexDirection: "column",
              gap: "8px",
            }}
          >
            <div style={{ fontSize: "0.78rem", color: "#5a667d", textAlign: "center", fontWeight: 600 }}>
              Quick Demo Access
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" }}>
              <button
                type="button"
                className="btn btn-outline"
                style={{ fontSize: "0.8rem", padding: "7px 10px" }}
                onClick={() => {
                  setEmail("student@indraprasthaneet.ac.in");
                  setPassword("Student@NA2026!");
                  setError(null);
                }}
              >
                Fill Student
              </button>
              <button
                type="button"
                className="btn btn-outline"
                style={{ fontSize: "0.8rem", padding: "7px 10px" }}
                onClick={() => {
                  setEmail("admin@indraprasthaneet.ac.in");
                  setPassword("Admin@NA2026!");
                  setError(null);
                }}
              >
                Fill Admin
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

