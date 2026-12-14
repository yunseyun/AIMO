"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { AuthError } from "@supabase/supabase-js";
import { btn } from "@/components/common/button-styles";
import { AUTH_REQUIRED } from "@/lib/config";
import { cn } from "@/lib/cn";
import { supabase } from "@/lib/supabase";

type Mode = "signin" | "signup";

const inputClass =
  "w-full rounded-[12px] border border-line-strong bg-white px-3 py-2.5 text-[14.5px] text-ink placeholder:text-faint focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15";

/** Supabase 오류 코드 → 사용자 문구. 모르는 오류는 일반 문구로 */
function authMessage(err: AuthError): string {
  switch (err.code) {
    case "invalid_credentials":
      return "이메일 또는 비밀번호가 맞지 않아요.";
    case "user_already_exists":
    case "email_exists":
      return "이미 가입한 이메일이에요. 로그인해 주세요.";
    case "weak_password":
      return "비밀번호를 6자 이상으로 정해 주세요.";
    case "email_not_confirmed":
      return "가입 확인 메일의 링크를 먼저 눌러 주세요.";
    case "email_address_invalid":
    case "validation_failed":
      return "이메일 주소를 다시 확인해 주세요.";
    case "over_request_rate_limit":
    case "over_email_send_rate_limit":
      return "요청이 너무 많았어요. 잠시 뒤 다시 시도해 주세요.";
    default:
      return "로그인하지 못했어요. 잠시 뒤 다시 시도해 주세요.";
  }
}

/**
 * 이메일 + 비밀번호 로그인·회원가입 (Supabase Auth).
 * 로그인되면 채팅 화면으로 간다. 이미 로그인한 상태로 들어오면 바로 넘긴다.
 * 가입 확인 메일을 켜 둔 프로젝트에서는 가입 직후 세션이 없으므로 메일 확인 안내를 보여준다.
 */
export function LoginForm() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  useEffect(() => {
    if (!AUTH_REQUIRED) return;
    void supabase()
      .auth.getSession()
      .then(({ data }) => {
        if (data.session) router.replace("/chat");
      });
  }, [router]);

  if (!AUTH_REQUIRED) {
    return (
      <Card>
        <p className="text-[14px] text-muted">지금은 Mock 모드라 로그인 없이 쓸 수 있어요.</p>
        <Link href="/chat" className={cn(btn.primary, "mt-4 w-full py-2.5")}>
          채팅으로 가기
        </Link>
      </Card>
    );
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    if (!email.trim() || !password) {
      setError("이메일과 비밀번호를 모두 적어 주세요.");
      return;
    }
    setBusy(true);
    const auth = supabase().auth;
    const { data, error: err } =
      mode === "signin"
        ? await auth.signInWithPassword({ email: email.trim(), password })
        : await auth.signUp({ email: email.trim(), password });
    setBusy(false);
    if (err) {
      setError(authMessage(err));
      return;
    }
    if (data.session) {
      router.replace("/chat");
      return;
    }
    // 가입 확인 메일을 켜 둔 경우
    setInfo("가입 확인 메일을 보냈어요. 메일의 링크를 누른 뒤 로그인해 주세요.");
    setMode("signin");
  };

  const switchMode = () => {
    setMode((m) => (m === "signin" ? "signup" : "signin"));
    setError(null);
    setInfo(null);
  };

  return (
    <Card>
      <h1 className="text-[21px] font-bold">{mode === "signin" ? "로그인" : "회원가입"}</h1>
      <p className="mt-1 text-[13.5px] text-muted">
        {mode === "signin" ? "이메일과 비밀번호로 들어와 주세요." : "이메일과 비밀번호만 있으면 바로 시작할 수 있어요."}
      </p>

      <form onSubmit={submit} noValidate className="mt-5 flex flex-col gap-3.5">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="login-email" className="text-[13px] font-bold">
            이메일
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className={inputClass}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="login-password" className="text-[13px] font-bold">
            비밀번호
          </label>
          <input
            id="login-password"
            type="password"
            autoComplete={mode === "signin" ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={mode === "signup" ? "6자 이상" : undefined}
            className={inputClass}
          />
        </div>
        {error ? (
          <p role="alert" className="text-[12.5px] font-medium text-pink-ink">
            {error}
          </p>
        ) : null}
        {info ? (
          <p role="status" className="text-[12.5px] font-medium text-violet-deep">
            {info}
          </p>
        ) : null}
        <button type="submit" disabled={busy} className={cn(btn.primary, "mt-1 w-full py-2.5")}>
          {busy ? (mode === "signin" ? "로그인하는 중…" : "가입하는 중…") : mode === "signin" ? "로그인" : "가입하고 시작하기"}
        </button>
      </form>

      <p className="mt-4 text-center text-[13px] text-muted">
        {mode === "signin" ? "처음이에요?" : "이미 계정이 있어요?"}{" "}
        <button type="button" onClick={switchMode} className="font-bold text-violet-deep underline">
          {mode === "signin" ? "회원가입" : "로그인"}
        </button>
      </p>
    </Card>
  );
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid min-h-dvh place-items-center px-4 py-10">
      <div className="w-full max-w-[400px]">
        <div className="mb-5 flex flex-col items-center gap-2">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/aimo/pet/wave.png" alt="" className="w-[80px]" />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/aimo/brand/wordmark.png" alt="AIMO" className="h-8 w-auto" />
          <p className="text-[13px] text-muted">Aim it. AIMO does the rest.</p>
        </div>
        <section className="rounded-lg border border-line bg-card px-6 py-6">{children}</section>
      </div>
    </main>
  );
}
