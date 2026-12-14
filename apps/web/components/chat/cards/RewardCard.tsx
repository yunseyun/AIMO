"use client";

import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { AcornIcon } from "@/components/common/icons";
import { getProgress, getRewards } from "@/lib/api/tasks";
import { formatMinutes } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import type { Task } from "@/types/api";

interface RewardCardProps {
  /** 완료 상태인 작업 */
  task: Task;
  /** 이 화면에서 방금 만든 완료 기록. 모르면(채팅에서 기록) 이력의 최신 기록으로 찾는다. */
  eventId?: number;
}

/**
 * 보상 카드 (가이드 §4.3 보조 카드). 작업 카드 아래에 붙는다.
 * GET /rewards의 거래 중 이 완료 기록(cause_event_id)이 만든 거래를 찾아 보여준다.
 * 서버 이력에 cause_event_id가 아직 없어서, 없을 때는 이 작업의 가장 최근 지급 거래를 쓴다.
 * - 도토리를 받았으면 "도토리 +N" 칩
 * - 작업 도토리는 예상 분을 누적해 지급하므로 0개일 수 있다 → 다음 도토리까지 남은 시간을 안내
 * - 거래가 없으면(계획 밖 작업 등) 카드를 그리지 않는다. 이유를 추측해 쓰지 않는다.
 * 지급 기준(30분당 1개)은 서버 설정값이라 화면에서 계산하지 않는다 (가이드 §8).
 */
export function RewardCard({ task, eventId }: RewardCardProps) {
  const rewards = useQuery({ queryKey: queryKeys.rewards, queryFn: getRewards });
  const progress = useQuery({
    queryKey: queryKeys.tasks.progress(task.id),
    queryFn: () => getProgress(task.id),
    enabled: eventId === undefined,
  });
  const causeId = eventId ?? progress.data?.at(-1)?.id;

  if (!rewards.data || causeId === undefined) return null;
  const taskTx = rewards.data.history.filter((h) => h.reward_type === "task" && h.target_id === task.id);
  // 서버 이력에 cause_event_id가 아직 없으면 이 작업의 가장 최근 지급 거래로 찾는다 (이력은 최신순)
  const tx = taskTx.some((h) => h.cause_event_id !== null)
    ? taskTx.find((h) => h.cause_event_id === causeId)
    : taskTx.find((h) => h.minutes_delta > 0);
  if (!tx) return null;

  const chip = "inline-flex items-center gap-1 rounded-full px-2.5 py-[3px] text-[12px] leading-[1.4]";
  return (
    <section aria-label="보상" className="self-stretch rounded-md bg-lav-soft px-4 py-3">
      <div className="flex flex-wrap gap-1.5">
        <span className={`${chip} bg-ok-bg text-ok-ink`}>
          <Check size={12} strokeWidth={2.6} aria-hidden="true" />
          완료 기록됨
        </span>
        {tx.acorn_delta > 0 ? (
          <span className={`${chip} bg-pink-bg text-pink-ink`}>
            <AcornIcon width={13} height={13} />
            도토리 +{tx.acorn_delta}
          </span>
        ) : null}
      </div>
      <p className="tabular mt-2 text-[13px] text-muted">
        {tx.acorn_delta > 0 ? "" : "이번 완료 시간은 다음 도토리에 쌓였어요 · "}
        지금 모은 도토리 <b className="text-ink">{rewards.data.balance}개</b> · 다음 도토리까지{" "}
        {formatMinutes(rewards.data.minutes_to_next_acorn)}
      </p>
    </section>
  );
}
