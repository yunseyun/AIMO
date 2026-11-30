import type { SVGProps } from "react";

/* 도토리·AI 반짝이 아이콘. AIMO_prototype.html의 ACORN, SPARK 상수를 옮겼다 (가이드 §7.2). */

export function AcornIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 16 16" width={16} height={16} aria-hidden="true" {...props}>
      <path d="M3.2 6.6h9.6c0 4-2.1 7.6-4.8 7.6S3.2 10.6 3.2 6.6z" fill="var(--color-acorn)" />
      <path d="M2.4 6.8C2.4 4.2 5 2.9 8 2.9s5.6 1.3 5.6 3.9z" fill="var(--color-acorn-deep)" />
      <path d="M8 3V1.2" stroke="var(--color-acorn-deep)" strokeWidth={1.5} strokeLinecap="round" />
    </svg>
  );
}

/** 색은 currentColor를 따른다. 기본 violet */
export function SparkIcon({ className, ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 20 20"
      width={18}
      height={18}
      fill="currentColor"
      aria-hidden="true"
      className={className ?? "text-violet"}
      {...props}
    >
      <path d="M10 1.8c.5 3.9 2.3 5.7 6.2 6.2-3.9.5-5.7 2.3-6.2 6.2-.5-3.9-2.3-5.7-6.2-6.2 3.9-.5 5.7-2.3 6.2-6.2z" />
      <path d="M15.6 13.2c.2 1.6 1 2.4 2.6 2.6-1.6.2-2.4 1-2.6 2.6-.2-1.6-1-2.4-2.6-2.6 1.6-.2 2.4-1 2.6-2.6z" opacity=".55" />
    </svg>
  );
}
