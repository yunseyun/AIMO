"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useMutation, useQueries, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { Target } from "lucide-react";
import { btn } from "@/components/common/button-styles";
import { EmptyState } from "@/components/common/EmptyState";
import { SeedDataButton } from "@/components/common/SeedDataButton";
import { useChat } from "@/hooks/useChat";
import { useSemester } from "@/hooks/useSemester";
import { getGoals, getRoadmap, updateGoal } from "@/lib/api/tasks";
import { cn } from "@/lib/cn";
import { formatMonthDay } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import type { Goal, GoalUpdate, Roadmap } from "@/types/api";

/**
 * 목표 패널 (가이드 §4.5 "목표").
 * - 학기 정보 박스: GET /semesters/current (헤더와 같은 캐시)
 * - 목표 카드: 완료 기준 · 기한 · 지금 단계(로드맵의 완료 안 된 첫 마일스톤) · [수정] [로드맵 보기 ›]
 * - [수정]은 제목·완료 기준만 PATCH /goals/{id}로 바로 반영한다 (가이드: 제목·완료 기준 수정은 바로 반영).
 *   기한·우선순위는 이 경로에서 바꿀 수 없어 폼에 두지 않는다.
 * - 우선순위 배지·↑↓는 Goal에 없는 필드라 두지 않는다 (가이드 §8).
 * - [+ 새 목표 추가]는 채팅으로 이어서 목표를 함께 정리한다.
 */
export function GoalsPanel() {
  const goals = useQuery({ queryKey: queryKeys.goals, queryFn: getGoals });
  // 지금 단계 표시용. 로드맵 패널과 같은 캐시를 쓴다.
  const roadmaps = useQueries({
    queries: (goals.data ?? []).map((g) => ({
      queryKey: queryKeys.tasks.roadmap(g.id),
      queryFn: () => getRoadmap(g.id),
    })),
  });
  const chat = useChat();
  const [editingId, setEditingId] = useState<number | null>(null);

  return (
    <div className="flex flex-col gap-4">
      <SemesterBox />
      <button
        type="button"
        onClick={() => chat.send("새 목표 추가하고 싶어")}
        disabled={chat.isWaiting || chat.isLoading}
        className={cn(btn.primary, "w-full py-2.5")}
      >
        + 새 목표 추가
      </button>

      {goals.isPending ? (
        <GoalsSkeleton />
      ) : goals.isError ? (
        <div className="flex flex-col items-center gap-2 py-10 text-center" role="alert">
          <p className="text-[14px] text-muted">목표를 불러오지 못했어요.</p>
          <button type="button" onClick={() => void goals.refetch()} className={btn.outline}>
            다시 불러오기
          </button>
        </div>
      ) : goals.data.length === 0 ? (
        <EmptyState
          title="아직 정한 목표가 없어요"
          hint="채팅에서 이번 학기 목표를 말해 주면 함께 정리해요."
          action={<SeedDataButton />}
        />
      ) : (
        goals.data.map((g, i) =>
          editingId === g.id ? (
            <GoalForm key={g.id} goal={g} onClose={() => setEditingId(null)} />
          ) : (
            <GoalCard key={g.id} goal={g} roadmap={roadmaps[i]} onEdit={() => setEditingId(g.id)} />
          ),
        )
      )}
    </div>
  );
}

function SemesterBox() {
  const semester = useSemester();
  let body;
  if (semester.isPending) {
    body = <span className="block h-4 w-3/5 animate-pulse rounded bg-lav-soft" aria-label="학기 정보를 불러오는 중" />;
  } else if (semester.isError) {
    body =
      (semester.error as { status?: number }).status === 404
        ? "아직 학기 기간이 설정되지 않았어요."
        : "학기 정보를 불러오지 못했어요.";
  } else {
    const { semester: s, week } = semester.data;
    body = (
      <>
        <b className="font-bold text-ink">{s.name}</b> · {formatMonthDay(s.start_date)} – {formatMonthDay(s.end_date)} ·{" "}
        {week >= 1 ? `${week}주 차` : "개강 전"}
      </>
    );
  }
  return (
    <section aria-label="학기 정보" className="tabular rounded-md bg-milk px-4 py-3 text-[13px] text-muted">
      {body}
    </section>
  );
}

function currentStage(roadmap: UseQueryResult<Roadmap> | undefined): { text: string; faint: boolean } {
  if (!roadmap || roadmap.isPending) return { text: "불러오는 중…", faint: true };
  if (roadmap.isError) return { text: "확인하지 못했어요", faint: true };
  const { milestones } = roadmap.data;
  if (milestones.length === 0) return { text: "아직 단계가 없어요", faint: true };
  const m = milestones.find((x) => x.status !== "done");
  if (!m) return { text: `${milestones.length}단계 모두 완료`, faint: false };
  return { text: `${m.month_index}개월 차 · ${m.title}`, faint: false };
}

const GOAL_STATUS: Record<string, { text: string; tone: string }> = {
  active: { text: "진행 중", tone: "bg-lav-soft text-violet-deep" },
  done: { text: "달성", tone: "bg-ok-bg text-ok-ink" },
};

function GoalCard({
  goal,
  roadmap,
  onEdit,
}: {
  goal: Goal;
  roadmap: UseQueryResult<Roadmap> | undefined;
  onEdit: () => void;
}) {
  const stage = currentStage(roadmap);
  const status = GOAL_STATUS[goal.status];
  return (
    <article aria-label={goal.title} className="flex flex-col gap-2.5 rounded-[20px] border border-line px-5 py-4">
      <div className="flex items-start gap-2.5">
        <Target size={20} strokeWidth={1.8} aria-hidden="true" className="mt-0.5 flex-none text-violet" />
        <h2 className="min-w-0 flex-1 text-[16.5px] font-bold [overflow-wrap:anywhere]">{goal.title}</h2>
        {status ? (
          <span className={cn("flex-none rounded-full px-2.5 py-[3px] text-[12px] leading-[1.4]", status.tone)}>
            {status.text}
          </span>
        ) : null}
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
        <dt className="text-muted">완료 기준</dt>
        <dd className={cn("[overflow-wrap:anywhere]", !goal.completion_criteria && "text-faint")}>
          {goal.completion_criteria || "아직 정하지 않았어요"}
        </dd>
        <dt className="text-muted">기한</dt>
        <dd className={cn(!goal.deadline && "text-faint")}>{goal.deadline ? formatMonthDay(goal.deadline) : "미정"}</dd>
        <dt className="text-muted">지금 단계</dt>
        <dd className={cn("[overflow-wrap:anywhere]", stage.faint && "text-faint")}>{stage.text}</dd>
      </dl>
      <div className="mt-1 flex flex-wrap gap-2">
        <button type="button" onClick={onEdit} className={btn.ghost} aria-label={`${goal.title} 수정`}>
          수정
        </button>
        <Link href="/roadmap" className={cn(btn.outline, "hover:bg-lav-soft/45")}>
          로드맵 보기 ›
        </Link>
      </div>
    </article>
  );
}

const inputClass =
  "w-full rounded-[12px] border border-line-strong bg-white px-3 py-2.5 text-[14.5px] text-ink placeholder:text-faint focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15";

/** 제목·완료 기준 수정. 바뀐 필드만 보낸다. 빈 완료 기준은 null(아직 정하지 않음)로 저장한다. */
function GoalForm({ goal, onClose }: { goal: Goal; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(goal.title);
  const [criteria, setCriteria] = useState(goal.completion_criteria ?? "");
  const [error, setError] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: (patch: GoalUpdate) => updateGoal(goal.id, patch),
    onSuccess: (updated) => {
      queryClient.setQueryData<Goal[]>(queryKeys.goals, (list) => list?.map((g) => (g.id === updated.id ? updated : g)));
      // 로드맵·작업 카드·레일이 목표 이름을 함께 보여준다.
      void queryClient.invalidateQueries({ queryKey: queryKeys.goals });
      void queryClient.invalidateQueries({ queryKey: queryKeys.tasks.roadmap(goal.id) });
      onClose();
    },
    onError: (err) => setError(err.message),
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const nextTitle = title.trim();
    if (!nextTitle) {
      setError("목표를 적어 주세요.");
      return;
    }
    const nextCriteria = criteria.trim() || null;
    const patch: GoalUpdate = {};
    if (nextTitle !== goal.title) patch.title = nextTitle;
    if (nextCriteria !== goal.completion_criteria) patch.completion_criteria = nextCriteria;
    if (Object.keys(patch).length === 0) {
      onClose();
      return;
    }
    setError(null);
    save.mutate(patch);
  };

  const titleId = `goal-${goal.id}-title`;
  const criteriaId = `goal-${goal.id}-criteria`;
  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label="목표 수정"
      className="flex flex-col gap-3.5 rounded-[20px] border-[1.5px] border-lav bg-lav-soft/25 px-5 py-4"
    >
      <h2 className="text-[16px] font-bold">목표 수정</h2>
      <div className="flex flex-col gap-1.5">
        <label htmlFor={titleId} className="text-[13px] font-bold">
          목표
        </label>
        <input
          id={titleId}
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={200}
          autoFocus
          className={inputClass}
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor={criteriaId} className="text-[13px] font-bold">
          완료 기준
        </label>
        <input
          id={criteriaId}
          type="text"
          value={criteria}
          onChange={(e) => setCriteria(e.target.value)}
          placeholder="무엇이 되면 '완성'인가요?"
          className={inputClass}
        />
      </div>
      {error ? (
        <p role="alert" className="text-[12.5px] font-medium text-pink-ink">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={save.isPending} className={btn.primary}>
          {save.isPending ? "저장하는 중…" : "저장"}
        </button>
        <button type="button" onClick={onClose} disabled={save.isPending} className={btn.outline}>
          취소
        </button>
      </div>
    </form>
  );
}

function GoalsSkeleton() {
  return (
    <div className="flex animate-pulse flex-col gap-4" role="status" aria-label="목표를 불러오는 중">
      {[0, 1].map((i) => (
        <div key={i} className="rounded-[20px] border border-line px-5 py-4">
          <div className="h-5 w-1/2 rounded bg-lav-soft" />
          {[0, 1, 2].map((j) => (
            <div key={j} className="mt-3 h-3 w-3/4 rounded bg-milk" />
          ))}
        </div>
      ))}
    </div>
  );
}
