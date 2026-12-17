"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { btn } from "@/components/common/button-styles";
import { MetricTiles } from "@/components/review/parts";
import { getWeeklyReview } from "@/lib/api/reviews";
import { queryKeys } from "@/lib/query-keys";

/** A dated reference, not model-supplied metrics. */
export function ReviewChatCard({ week, onAsk, chatBusy }: { week: string; onAsk: (text: string) => void; chatBusy: boolean }) {
  const review = useQuery({ queryKey: [...queryKeys.reviews.all, "dated", week], queryFn: () => getWeeklyReview(week) });
  return (
    <section className="rounded-[20px] border border-line bg-card px-4 py-3">
      <h3 className="text-sm font-bold">{week} 시작 주간 회고</h3>
      <p className="my-2 text-[12px] text-muted">생성 시점에 저장한 기록 기준</p>
      {review.isPending ? <p>회고를 불러오는 중…</p> : review.isError ? (
        <button type="button" className={btn.outline} onClick={() => void review.refetch()}>다시 불러오기</button>
      ) : review.data ? (
        <>
          <MetricTiles metrics={review.data.metrics} />
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" disabled={chatBusy} className={btn.outline} onClick={() => onAsk(`${week} 주 회고 근거 알려줘`)}>근거 보기</button>
            <button type="button" disabled={chatBusy} className={btn.outline} onClick={() => onAsk(`${week} 주 회고 기준 다음 주 뭐부터 할까`)}>다음 행동</button>
          </div>
        </>
      ) : <p className="text-sm text-muted">저장된 회고가 없어요.</p>}
      <Link href="/review" className={`${btn.ghost} mt-2`}>전체 회고 화면</Link>
    </section>
  );
}
