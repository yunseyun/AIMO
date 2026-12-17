"use client";

/*
 * 입력창 아래 빠른 칩 (가이드 §4.1). 최대 5개.
 *
 * 칩은 버튼 글자 그대로 보낸다. 사용자가 말하지 않은 사실(시간이 줄었다, 피곤했다 같은 사유)을
 * 대신 보내면 AI가 그대로 기록하므로(service-policy: 사유는 사용자가 말한 그대로 저장) 넣지 않는다.
 * 구체적인 내용은 AI가 되묻는다.
 *
 * 맨 앞 칩은 이번 주 첫 미완료 작업으로 만든 "○○ 끝냈어"다. 실제 작업 제목이라
 * 누르는 것 자체가 사용자의 보고가 된다.
 */
const QUICK_CHIPS = ["이번 주 계획 조정해 줘", "못 했어", "목표 추가하고 싶어", "이번 주 회고하기"] as const;

const MAX_CHIPS = 5;

interface QuickChipsProps {
  onPick: (text: string) => void;
  disabled: boolean;
  /** 맨 앞에 붙일 칩 (예: "주제 후보 3개 정리 끝냈어") */
  leading?: string;
}

export function QuickChips({ onPick, disabled, leading }: QuickChipsProps) {
  const chips = [...(leading ? [leading] : []), ...QUICK_CHIPS].slice(0, MAX_CHIPS);
  return (
    <div role="group" aria-label="빠른 입력" className="flex flex-wrap gap-1.5 px-1 pt-2">
      {chips.map((text) => (
        <button
          key={text}
          type="button"
          onClick={() => onPick(text)}
          disabled={disabled}
          className="max-w-full truncate rounded-full border border-line-strong bg-card px-3 py-1.5 text-[13px] text-ink transition-colors hover:border-violet hover:bg-lav-soft disabled:opacity-50 disabled:hover:border-line-strong disabled:hover:bg-card"
        >
          {text}
        </button>
      ))}
    </div>
  );
}
