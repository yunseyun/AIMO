import { AcornIcon } from "@/components/common/icons";

interface AppHeaderProps {
  /** 예: "2026년 2학기 · 3주 차". 서버의 현재 학기에서 만든다. 없으면 표시하지 않는다. */
  semesterLabel?: string;
  /** 도토리 잔액(GET /rewards). 없으면 배지를 표시하지 않는다. */
  acornBalance?: number;
}

/** 헤더: 글자 로고 · 태그라인 · 학기 · 도토리 (AIMO_frontend_guide.md §2.1) */
export function AppHeader({ semesterLabel, acornBalance }: AppHeaderProps) {
  return (
    <header className="flex items-center gap-3 px-3 pt-3 desk:px-4 desk:pt-4">
      {/* 로고 이미지는 크기 변경이 없어 일반 img로 둔다. 접근성 텍스트 "AIMO" 필수 (§7.1) */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/aimo/brand/wordmark.png" alt="AIMO" className="h-7 w-auto" />
      <p className="hidden text-[13px] text-muted desk:block">Aim it. AIMO does the rest.</p>

      <div className="ml-auto flex items-center gap-3">
        {semesterLabel ? (
          <span className="tabular hidden text-[13px] text-muted desk:inline">{semesterLabel}</span>
        ) : null}
        {acornBalance !== undefined ? (
          <span
            className="tabular inline-flex items-center gap-1 rounded-full bg-cream px-3 py-1 text-[13px] font-medium text-acorn-deep"
            aria-label={`도토리 ${acornBalance}개`}
          >
            <AcornIcon />
            {acornBalance}
          </span>
        ) : null}
      </div>
    </header>
  );
}
