"use client";

import { useId, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { btn } from "@/components/common/button-styles";
import { ErrorText, LoadFailed, Loading, Section } from "@/components/settings/Section";
import {
  confirmAvailability,
  getAvailabilityPattern,
  putAvailability,
  putAvailabilityPattern,
  undoAvailability,
} from "@/lib/api/availability";
import { getLoad } from "@/lib/api/tasks";
import { formatMinutes } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import { thisWeekStart } from "@/lib/week";
import type { AvailabilityPattern, Load } from "@/types/api";

/** 이번 주 가용 시간(PUT /availability)과 하루 기본값(PUT /availability-pattern) */
export function AvailabilitySection() {
  const load = useQuery({ queryKey: queryKeys.load.week(), queryFn: () => getLoad() });
  const pattern = useQuery({ queryKey: queryKeys.availabilityPattern, queryFn: getAvailabilityPattern });
  return (
    <Section title="가용 시간" hint="공부와 활동에 쓸 수 있는 시간이에요. 여유를 남기고 이 안에서 계획을 세워요.">
      {load.isPending ? (
        <Loading label="가용 시간을 불러오는 중" />
      ) : load.isError ? (
        <LoadFailed onRetry={() => void load.refetch()} />
      ) : (
        // 서버 값이 바뀌면(채팅에서 말한 경우 등) 입력칸도 새 값으로 다시 시작한다
        <ThisWeekForm key={`${load.data.available_minutes}-${load.data.availability_confirmed}`} load={load.data} />
      )}
      <div className="mt-4 border-t border-line pt-3.5">
        <h3 className="text-[13.5px] font-bold">하루 기본 시간</h3>
        <p className="mb-2 text-[12.5px] text-muted">
          지난주에 정한 시간이 없을 때 이 값으로 제안해요. 이미 정한 주는 바뀌지 않아요.
        </p>
        {pattern.isPending ? (
          <Loading label="기본 시간을 불러오는 중" />
        ) : pattern.isError ? (
          <LoadFailed onRetry={() => void pattern.refetch()} />
        ) : (
          <PatternForm initial={pattern.data} />
        )}
      </div>
    </Section>
  );
}

/** "시간" 입력값 → 분. 잘못된 값이면 null */
function toMinutes(hours: string, maxHours: number): number | null {
  const n = Number(hours);
  return hours.trim() !== "" && Number.isFinite(n) && n >= 0 && n <= maxHours ? Math.round(n * 60) : null;
}
const toHours = (minutes: number | null | undefined) =>
  minutes == null ? "" : String(Math.round((minutes / 60) * 100) / 100);

function HoursInput({
  label,
  value,
  max,
  onChange,
}: {
  label: string;
  value: string;
  max: number;
  onChange: (value: string) => void;
}) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="min-w-[84px]">
        {label}
      </label>
      <input
        id={id}
        type="number"
        inputMode="decimal"
        min={0}
        max={max}
        step={0.5}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="tabular w-20 rounded-[12px] border border-line-strong bg-white px-3 py-1.5 text-[14px] text-ink focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15"
      />
      <span>시간</span>
    </div>
  );
}

function ThisWeekForm({ load }: { load: Load }) {
  const queryClient = useQueryClient();
  const [hours, setHours] = useState(toHours(load.available_minutes));
  const [invalid, setInvalid] = useState(false);
  const save = useMutation({
    mutationFn: (action: { minutes: number } | "confirm" | "undo") => {
      const week = thisWeekStart();
      if (action === "confirm") return confirmAvailability(week);
      if (action === "undo") return undoAvailability(week);
      return putAvailability({ week_start: week, available_minutes: action.minutes, source: "user" });
    },
    onSettled: () => {
      // 가용 시간이 바뀌면 승인한 조정안을 되돌릴 수 없게 된다 → 변경 이력도 다시 읽는다
      void queryClient.invalidateQueries({ queryKey: queryKeys.proposals.history });
      return queryClient.invalidateQueries({ queryKey: queryKeys.load.all });
    },
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const minutes = toMinutes(hours, 168);
    setInvalid(minutes === null);
    if (minutes !== null) save.mutate({ minutes });
  };
  // 지난주 값·기본값으로 만든 제안값이라 아직 확인하지 않은 상태
  const suggested = load.available_minutes !== null && load.availability_confirmed === false;

  return (
    <form onSubmit={submit} noValidate aria-label="이번 주 가용 시간" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <HoursInput
          label="이번 주 전체"
          value={hours}
          max={168}
          onChange={(v) => {
            setHours(v);
            setInvalid(false);
          }}
        />
        <button type="submit" disabled={save.isPending} className={btn.primary}>
          {save.isPending ? "저장하는 중…" : "저장"}
        </button>
        {suggested ? (
          <button type="button" onClick={() => save.mutate("confirm")} disabled={save.isPending} className={btn.outline}>
            이대로 쓸게
          </button>
        ) : null}
      </div>
      {invalid ? <ErrorText>0~168 사이의 시간을 적어 주세요.</ErrorText> : null}
      {save.isError ? <ErrorText>{save.error.message}</ErrorText> : null}
      {load.available_minutes === null ? (
        <p className="text-[12.5px] text-muted">
          아직 정하지 않았어요. 정하면 계획이 시간 안에 들어오는지 확인할 수 있어요.
        </p>
      ) : (
        <p className="tabular text-[12.5px] text-muted">
          {suggested
            ? load.availability_source === "last_week"
              ? "지난주 값으로 제안한 시간이에요. "
              : "하루 기본 시간으로 제안한 시간이에요. "
            : null}
          여유를 빼고 {formatMinutes(load.usable_minutes ?? 0)}까지 계획해요.
          {suggested ? null : (
            <>
              {" "}
              <button
                type="button"
                onClick={() => save.mutate("undo")}
                disabled={save.isPending}
                className="font-bold text-violet-deep underline disabled:opacity-50"
              >
                마지막 변경 취소
              </button>
            </>
          )}
        </p>
      )}
    </form>
  );
}

function PatternForm({ initial }: { initial: AvailabilityPattern | null }) {
  const queryClient = useQueryClient();
  const [weekday, setWeekday] = useState(toHours(initial?.weekday_minutes));
  const [weekend, setWeekend] = useState(toHours(initial?.weekend_minutes));
  const [invalid, setInvalid] = useState(false);
  const save = useMutation({
    mutationFn: putAvailabilityPattern,
    onSuccess: (pattern) => {
      queryClient.setQueryData(queryKeys.availabilityPattern, pattern);
      // 이번 주 값이 아직 없으면 서버가 이 기본값으로 제안한다
      void queryClient.invalidateQueries({ queryKey: queryKeys.load.all });
    },
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const weekday_minutes = toMinutes(weekday, 24);
    const weekend_minutes = toMinutes(weekend, 24);
    if (weekday_minutes === null || weekend_minutes === null) return setInvalid(true);
    setInvalid(false);
    save.mutate({ weekday_minutes, weekend_minutes });
  };
  const edit = (set: (v: string) => void) => (v: string) => {
    set(v);
    setInvalid(false);
    if (!save.isPending) save.reset();
  };

  return (
    <form onSubmit={submit} noValidate aria-label="하루 기본 시간" className="flex flex-col gap-2">
      <HoursInput label="평일 하루" value={weekday} max={24} onChange={edit(setWeekday)} />
      <HoursInput label="주말 하루" value={weekend} max={24} onChange={edit(setWeekend)} />
      {invalid ? <ErrorText>평일과 주말 모두 0~24 사이의 시간을 적어 주세요.</ErrorText> : null}
      {save.isError ? <ErrorText>{save.error.message}</ErrorText> : null}
      <div className="flex items-center gap-2.5">
        <button type="submit" disabled={save.isPending} className={btn.outline}>
          {save.isPending ? "저장하는 중…" : "기본 시간 저장"}
        </button>
        {save.isSuccess ? (
          <span role="status" className="text-[12.5px] text-ok-ink">
            저장했어요
          </span>
        ) : null}
      </div>
    </form>
  );
}
