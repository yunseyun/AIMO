"use client";

import { useState, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { btn } from "@/components/common/button-styles";
import { SemesterForm, SEMESTER_ROWS, showSemesterValue } from "@/components/common/SemesterForm";
import { ErrorText, LoadFailed, Loading, Section } from "@/components/settings/Section";
import { useAskInChat } from "@/hooks/useAskInChat";
import { useSemester } from "@/hooks/useSemester";
import { updateSemester } from "@/lib/api/semesters";
import { cn } from "@/lib/cn";
import { queryKeys } from "@/lib/query-keys";
import type { SemesterChanges } from "@/types/api";

/** 현재 학기 보기·수정 (PATCH /semesters/{id}). 새 학기는 채팅에서 만든다 */
export function SemesterSection() {
  const queryClient = useQueryClient();
  const semester = useSemester();
  const chat = useAskInChat();
  const [editing, setEditing] = useState(false);
  const save = useMutation({
    mutationFn: ({ id, changes }: { id: number; changes: SemesterChanges }) => updateSemester(id, changes),
    onSuccess: () => {
      setEditing(false);
      void queryClient.invalidateQueries({ queryKey: queryKeys.semester });
      void queryClient.invalidateQueries({ queryKey: queryKeys.drafts.all });
    },
  });

  let body: ReactNode;
  if (semester.isPending) {
    body = <Loading label="학기를 불러오는 중" />;
  } else if (semester.isError) {
    body =
      (semester.error as { status?: number }).status === 404 ? (
        <div className="flex flex-col items-start gap-2">
          <p className="text-muted">아직 학기가 없어요. 채팅에서 이름과 기간을 알려주면 함께 정리해요.</p>
          <button
            type="button"
            onClick={() => chat.ask("학기를 정하고 싶어")}
            disabled={chat.disabled}
            className={btn.outline}
          >
            채팅에서 정하기
          </button>
        </div>
      ) : (
        <LoadFailed onRetry={() => void semester.refetch()} />
      );
  } else {
    const s = semester.data.semester;
    body = editing ? (
      <>
        <SemesterForm
          initial={s}
          busy={save.isPending}
          disabled={save.isPending}
          submitLabel="저장"
          onCancel={() => setEditing(false)}
          onSubmit={(changes) => save.mutate({ id: s.id, changes })}
        />
        {save.isError ? (
          <div className="mt-2">
            <ErrorText>{save.error.message}</ErrorText>
          </div>
        ) : null}
      </>
    ) : (
      <>
        <dl className="tabular grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
          {SEMESTER_ROWS.map(({ key, label }) => (
            <div key={key} className="contents">
              <dt className="text-muted">{label}</dt>
              <dd className="font-medium [overflow-wrap:anywhere]">{showSemesterValue(key, s[key])}</dd>
            </div>
          ))}
        </dl>
        <button
          type="button"
          onClick={() => {
            save.reset();
            setEditing(true);
          }}
          className={cn(btn.ghost, "mt-3")}
        >
          수정
        </button>
      </>
    );
  }
  return <Section title="학기">{body}</Section>;
}
