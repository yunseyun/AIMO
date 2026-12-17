import type { ReactNode } from "react";

/** 설정 화면의 한 묶음 */
export function Section({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="rounded-[20px] border border-line px-5 py-4 text-[14px]">
      <h2 className="text-[16px] font-bold">{title}</h2>
      {hint ? <p className="mt-0.5 text-[12.5px] text-muted">{hint}</p> : null}
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="text-[12.5px] text-pink-ink [overflow-wrap:anywhere]">
      {children}
    </p>
  );
}

export function Loading({ label }: { label: string }) {
  return <div className="h-16 animate-pulse rounded-sm bg-milk" role="status" aria-label={label} />;
}

/** 조회 실패 안내 + 다시 시도 */
export function LoadFailed({ onRetry }: { onRetry: () => void }) {
  return (
    <p role="alert" className="text-[13px] text-muted">
      불러오지 못했어요 ·{" "}
      <button type="button" onClick={onRetry} className="font-bold text-violet-deep underline">
        다시 불러오기
      </button>
    </p>
  );
}
