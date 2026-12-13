"use client";

import { useQuery } from "@tanstack/react-query";
import { getCurrentSemester } from "@/lib/api/semesters";
import { semesterWeek, thisWeekStart } from "@/lib/week";
import { queryKeys } from "@/lib/query-keys";
import type { Semester } from "@/types/api";

/** 현재 학기 + 이번 주가 몇 주 차인지. week ≤ 0이면 개강 전 */
export interface CurrentSemester {
  semester: Semester;
  week: number;
}

/**
 * GET /semesters/current. 헤더와 목표 패널이 같은 캐시를 쓴다.
 * 오늘 날짜는 렌더링 중에 읽지 않도록 조회할 때 주 차를 계산해 함께 담는다.
 * 학기가 없으면(404) 다시 시도하지 않는다. 학기 설정은 시작 페이지·설정 단계에서 다룬다.
 */
export function useSemester() {
  return useQuery<CurrentSemester>({
    queryKey: queryKeys.semester,
    queryFn: async () => {
      const semester = await getCurrentSemester();
      return { semester, week: semesterWeek(semester.start_date, thisWeekStart()) };
    },
    retry: (count, err) => (err as { status?: number }).status !== 404 && count < 2,
  });
}

/** 헤더용 "2026년 2학기 · 15주 차" */
export function semesterLabel({ semester, week }: CurrentSemester): string {
  return `${semester.name} · ${week >= 1 ? `${week}주 차` : "개강 전"}`;
}
