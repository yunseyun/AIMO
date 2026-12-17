"use client";

import { useState } from "react";
import { CalendarDays } from "lucide-react";
import { btn } from "@/components/common/button-styles";
import { SEMESTER_ROWS as ROWS, SemesterForm, showSemesterValue as showValue } from "@/components/common/SemesterForm";
import { DraftResult } from "@/components/chat/cards/DraftResult";
import { useDraftCard } from "@/hooks/useDraftCard";
import { cn } from "@/lib/cn";
import type { SemesterCardRef, SemesterChanges } from "@/types/api";

type PendingRef = Extract<SemesterCardRef, { status: "pending" }>;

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
