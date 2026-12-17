"use client";

import { useId, useState, type FormEvent } from "react";
import { btn } from "@/components/common/button-styles";
import { formatFullDate } from "@/lib/format";
import { todaySeoul } from "@/lib/week";
import type { SemesterChanges } from "@/types/api";

type Fields = Required<SemesterChanges>;

export const SEMESTER_ROWS: { key: keyof Fields; label: string }[] = [
  { key: "name", label: "학기 이름" },
  { key: "start_date", label: "시작일" },
  { key: "end_date", label: "종료일" },
];

export const showSemesterValue = (key: keyof Fields, value: string) => (key === "name" ? value : formatFullDate(value));

const inputClass =
  "w-full rounded-[12px] border border-line-strong bg-white px-3 py-2 text-[14px] text-ink focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15";

/** 학기 이름·기간 수정 폼. 바뀐 값만 돌려준다. 확인 카드와 설정에서 함께 쓴다 */
export function SemesterForm({
  initial,
  busy,
  disabled,
  submitLabel = "이렇게 고칠게",
  onCancel,
  onSubmit,
}: {
  initial: Fields;
  busy: boolean;
  disabled: boolean;
  submitLabel?: string;
  onCancel: () => void;
  onSubmit: (changes: SemesterChanges) => void;
}) {
  const id = useId();
  const [values, setValues] = useState<Fields>({
    name: initial.name,
    start_date: initial.start_date,
    end_date: initial.end_date,
  });
  const [error, setError] = useState<string | null>(null);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const next: Fields = { ...values, name: values.name.trim() };
    if (!next.name || !next.start_date || !next.end_date) return setError("세 항목을 모두 적어 주세요.");
    if (next.end_date < next.start_date) return setError("종료일이 시작일보다 빨라요.");
    if (next.end_date < todaySeoul()) return setError("이미 끝난 기간이에요. 종료일을 다시 확인해 주세요.");
    setError(null);
    const changes: SemesterChanges = {};
    for (const { key } of SEMESTER_ROWS) if (next[key] !== initial[key]) changes[key] = next[key];
    // 바꾼 것이 없으면 보낼 것도 없다
    if (Object.keys(changes).length === 0) return onCancel();
    onSubmit(changes);
  };

  return (
    <form onSubmit={submit} noValidate className="mt-3 flex flex-col gap-2.5">
      {SEMESTER_ROWS.map(({ key, label }) => (
        <div key={key} className="flex flex-col gap-1">
          <label htmlFor={`${id}-${key}`} className="text-[12.5px] text-muted">
            {label}
          </label>
          <input
            id={`${id}-${key}`}
            type={key === "name" ? "text" : "date"}
            maxLength={key === "name" ? 100 : undefined}
            max={key === "name" ? undefined : "9999-12-31"}
            value={values[key]}
            onChange={(e) => {
              setValues((v) => ({ ...v, [key]: e.target.value }));
              setError(null);
            }}
            className={inputClass}
          />
        </div>
      ))}
      {error ? (
        <p role="alert" className="text-[12.5px] text-pink-ink">
          {error}
        </p>
      ) : null}
      <div className="mt-1 flex flex-wrap gap-2">
        <button type="submit" disabled={disabled} className={btn.primary}>
          {busy ? "확인하는 중…" : submitLabel}
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className={btn.ghost}>
          취소
        </button>
      </div>
    </form>
  );
}
