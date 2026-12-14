import type { Metadata } from "next";
import { LoginForm } from "@/components/auth/LoginForm";

export const metadata: Metadata = { title: "로그인 · AIMO" };

// 이메일 + 비밀번호 로그인 (Supabase Auth). 앱 화면(채팅 등) 바깥의 단독 페이지.
export default function LoginPage() {
  return <LoginForm />;
}
