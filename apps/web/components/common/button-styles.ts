import { cn } from "@/lib/cn";

/** 가이드 §4.7 버튼: 완전히 둥글게, 14px. primary(violet) · outline(lav 테두리) · ghost(milk) */
const base =
  "inline-flex items-center justify-center rounded-full px-4 py-[7px] text-[14px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";

export const btn = {
  primary: cn(base, "bg-violet text-white enabled:hover:bg-violet-deep"),
  outline: cn(base, "border border-lav bg-card text-violet-deep enabled:hover:bg-lav-soft/45"),
  ghost: cn(base, "border border-line bg-milk text-ink enabled:hover:border-line-strong"),
};
