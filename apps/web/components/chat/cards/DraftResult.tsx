import type { DraftCard } from "@/hooks/useDraftCard";

interface DraftResultProps {
  draft: DraftCard;
  /** 확정된 뒤 문구 */
  savedText: string;
}

/** 초안 카드 아래 결과 줄: 처리된 상태, 상태 확인 실패, 처리 실패 안내 */
export function DraftResult({ draft, savedText }: DraftResultProps) {
  return (
    <>
      {draft.status === "saved" ? (
        <p role="status" className="mt-3 text-[12.5px] text-ok-ink">
          {savedText}
        </p>
      ) : draft.status === "superseded" ? (
        <p className="mt-3 text-[12.5px] text-muted">지난 초안이에요. 가장 최근 카드에서 확인해 주세요.</p>
      ) : draft.status === "rejected" ? (
        <p className="mt-3 text-[12.5px] text-muted">취소한 초안이에요. 저장하지 않았어요.</p>
      ) : draft.statusFailed ? (
        <p role="alert" className="mt-3 text-[12.5px] text-pink-ink">
          {draft.notFound ? (
            "이 초안을 찾을 수 없어요."
          ) : (
            <>
              지금 상태를 확인하지 못했어요 ·{" "}
              <button type="button" onClick={draft.recheck} className="font-bold underline">
                다시 확인
              </button>
            </>
          )}
        </p>
      ) : null}
      {/* 응답만 못 받고 저장된 경우처럼, 처리가 끝난 초안에는 오류를 남기지 않는다 */}
      {draft.error && (draft.status === undefined || draft.status === "pending") ? (
        <p role="alert" className="mt-2.5 text-[12.5px] text-pink-ink [overflow-wrap:anywhere]">
          {draft.error}
        </p>
      ) : null}
    </>
  );
}
