"use client";

/*
 * 입력창 아래 빠른 칩 (가이드 §4.1). 최대 5개.
 *
 * 칩은 버튼 글자 그대로 보낸다. 사용자가 말하지 않은 사실(시간이 줄었다, 피곤했다 같은 사유)을
 * 대신 보내면 AI가 그대로 기록하므로(service-policy: 사유는 사용자가 말한 그대로 저장) 넣지 않는다.
 * 구체적인 내용은 AI가 되묻는다.
 *
 * TODO(3단계 레일): 이번 주 첫 미완료 작업으로 "○○ 끝냈어" 칩을 맨 앞에 추가한다.
 */
const QUICK_CHIPS = ["계획 조정해 줘", "못 했어", "목표 추가하고 싶어", "이번 주 회고하기"] as const;

const MAX_CHIPS = 5;

interface QuickChipsProps {
  onPick: (text: string) => void;
  disabled: boolean;
}

export function QuickChips({ onPick, disabled }: QuickChipsProps) {
  return (
    <div role="group" aria-label="빠른 입력" className="flex flex-wrap gap-1.5 px-1 pt-2">
      {QUICK_CHIPS.slice(0, MAX_CHIPS).map((text) => (
        <button
          key={text}
          type="button"
          onClick={() => onPick(text)}
          disabled={disabled}
          className="rounded-full border border-line-strong bg-card px-3 py-1.5 text-[13px] text-ink transition-colors hover:border-violet hover:bg-lav-soft disabled:opacity-50 disabled:hover:border-line-strong disabled:hover:bg-card"
        >
          {text}
        </button>
      ))}
    </div>
  );
}
