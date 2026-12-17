"use client";

import { useId, useState, type FormEvent } from "react";
import { CalendarDays } from "lucide-react";
import { btn } from "@/components/common/button-styles";
import { DraftResult } from "@/components/chat/cards/DraftResult";
import { useDraftCard } from "@/hooks/useDraftCard";
import { cn } from "@/lib/cn";
import { formatFullDate } from "@/lib/format";
import { todaySeoul } from "@/lib/week";
import type { SemesterCardRef, SemesterChanges } from "@/types/api";

type PendingRef = Extract<SemesterCardRef, { status: "pending" }>;
type Fields = Required<SemesterChanges>;

const ROWS: { key: keyof Fields; label: string }[] = [
  { key: "name", label: "학기 이름" },
  { key: "start_date", label: "시작일" },
  { key: "end_date", label: "종료일" },
];

const showValue = (key: keyof Fields, value: string) => (key === "name" ? value : formatFullDate(value));

/**
 * 학기 확인 카드 (`semester_card` 초안). AI가 대화로 모은 학기 정보를 사용자가 확인한다.
 * - [확정하기]: confirm_semester_draft. 이때 처음 저장된다.
 * - [수정하기]: 바꾼 값만 revise_semester_draft로 보낸다. 서버가 검증해 새 카드를 주고, 이 카드는 지난 초안이 된다.
 * - 등록된 학기를 고치는 카드(update·reuse)에는 [취소]를 둔다. 등록된 학기는 그대로다.
 */
export function SemesterCard({ data }: { data: PendingRef }) {
  const draft = useDraftCard(data.draft_id);
  const [editing, setEditing] = useState(false);
  const closed = draft.status !== undefined && draft.status !== "pending";

  const revise = async (changes: SemesterChanges) => {
    const said = ROWS.filter(({ key }) => changes[key] !== undefined)
      .map(({ key, label }) => `${label} ${showValue(key, changes[key]!)}`)
      .join(", ");
    const ok = await draft.run({ type: "revise_semester_draft", draft_id: data.draft_id, changes }, `학기 정보 수정할게: ${said}`);
    if (ok) setEditing(false);
  };

  return (
    <article
      aria-label="학기 정보 확인"
      className={cn("self-stretch rounded-md border border-line bg-card px-4 py-3.5", closed && "bg-milk")}
    >
      <h3 className="flex items-center gap-1.5 text-[15.5px] font-bold">
        <CalendarDays size={17} strokeWidth={1.8} aria-hidden="true" className="flex-none text-violet" />
        학기 정보 확인
      </h3>

      {editing && !closed ? (
        <SemesterForm
          initial={data}
          busy={draft.running !== null}
          disabled={!draft.canAct}
          onCancel={() => setEditing(false)}
          onSubmit={(changes) => void revise(changes)}
        />
      ) : (
        <>
          <dl className="tabular mt-2.5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[13.5px]">
            {ROWS.map(({ key, label }) => (
              <div key={key} className="contents">
                <dt className="text-muted">{label}</dt>
                <dd className="font-medium [overflow-wrap:anywhere]">{showValue(key, data[key])}</dd>
              </div>
            ))}
          </dl>
          {closed ? null : (
            <div className="mt-3.5 flex flex-wrap gap-2">
              <button type="button" onClick={() => setEditing(true)} disabled={!draft.canAct} className={btn.outline}>
                수정하기
              </button>
              <button
                type="button"
                onClick={() => void draft.run({ type: "confirm_semester_draft", draft_id: data.draft_id }, "이 학기 정보로 확정할게")}
                disabled={!draft.canAct}
                className={btn.primary}
              >
                {draft.running === "confirm_semester_draft" ? "저장하는 중…" : "확정하기"}
              </button>
              {data.mode === "create" ? null : (
                <button
                  type="button"
                  onClick={() => void draft.run({ type: "reject_onboarding_draft", draft_id: data.draft_id }, "학기 정보는 그대로 둘게")}
                  disabled={!draft.canAct}
                  className={btn.ghost}
                >
                  취소
                </button>
              )}
            </div>
          )}
        </>
      )}

      <DraftResult draft={draft} savedText="확정한 학기예요" />
    </article>
  );
}

const inputClass =
  "w-full rounded-[12px] border border-line-strong bg-white px-3 py-2 text-[14px] text-ink focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15";

function SemesterForm({
  initial,
  busy,
  disabled,
  onCancel,
  onSubmit,
}: {
  initial: Fields;
  busy: boolean;
  disabled: boolean;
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
    for (const { key } of ROWS) if (next[key] !== initial[key]) changes[key] = next[key];
    // 바꾼 것이 없으면 보낼 것도 없다
    if (Object.keys(changes).length === 0) return onCancel();
    onSubmit(changes);
  };

  return (
    <form onSubmit={submit} noValidate className="mt-3 flex flex-col gap-2.5">
      {ROWS.map(({ key, label }) => (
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
          {busy ? "확인하는 중…" : "이렇게 고칠게"}
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className={btn.ghost}>
          취소
        </button>
      </div>
    </form>
  );
}
