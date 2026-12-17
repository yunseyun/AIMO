"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Target } from "lucide-react";
import { getRoadmap } from "@/lib/api/tasks";
import { formatMonthDay } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";

/** 저장된 목표 하나를 짧게 보여주고 로드맵으로 잇는다 (`roadmap`, `goal_card {goal_id}`). */
export function GoalLinkCard({ goalId }: { goalId: number }) {
  // 로드맵·목표 패널과 같은 캐시
  const roadmap = useQuery({ queryKey: queryKeys.tasks.roadmap(goalId), queryFn: () => getRoadmap(goalId) });
  const goal = roadmap.data?.goal;
  return (
    <Link
      href="/roadmap"
      className="flex items-center gap-2.5 self-stretch rounded-md border border-line bg-card px-4 py-3 transition-colors hover:border-violet"
    >
      <Target size={18} strokeWidth={1.8} aria-hidden="true" className="flex-none text-violet" />
      <span className="min-w-0 flex-1">
        <b className="block truncate text-[14.5px] font-bold">{goal?.title ?? "목표 로드맵"}</b>
        <span className="tabular text-[12.5px] text-muted">
          {goal
            ? `${roadmap.data!.milestones.length}단계 · 기한 ${goal.deadline ? formatMonthDay(goal.deadline) : "미정"}`
            : roadmap.isError
              ? "목표 정보를 불러오지 못했어요"
              : "불러오는 중…"}
        </span>
      </span>
      <span className="inline-flex flex-none items-center text-[13px] font-medium text-violet-deep">
        로드맵 보기
        <ChevronRight size={15} aria-hidden="true" />
      </span>
    </Link>
  );
}
