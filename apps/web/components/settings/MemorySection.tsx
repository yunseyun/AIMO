"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { btn } from "@/components/common/button-styles";
import { ErrorText, LoadFailed, Loading, Section } from "@/components/settings/Section";
import { Switch } from "@/components/settings/Switch";
import { confirmMemory, deleteMemory, getMemories, updateMemory } from "@/lib/api/memories";
import { cn } from "@/lib/cn";
import { queryKeys } from "@/lib/query-keys";
import type { Memory, MemoryUpdate } from "@/types/api";

const GROUPS: { kind: Memory["kind"]; title: string; empty: string }[] = [
  { kind: "stated", title: "내가 말한 선호", empty: "아직 저장한 선호가 없어요." },
  { kind: "inferred", title: "기록에서 찾은 패턴", empty: "아직 판단할 기록이 충분하지 않아요." },
];

/** AI가 알게 된 나 (GET /memories). 끄면 목록에 남고 추천에만 쓰지 않는다. 지우면 되돌릴 수 없다 */
export function MemorySection() {
  const memories = useQuery({ queryKey: queryKeys.memories, queryFn: getMemories });
  return (
    <Section title="AI가 알게 된 나" hint="작업 시간 단위·집중 시간대·유지 선호를 추천에 참고해요. 다른 형식의 기억은 목록에만 남을 수 있어요. 꺼 두면 추천에 쓰지 않아요.">
      {memories.isPending ? (
        <Loading label="기억을 불러오는 중" />
      ) : memories.isError ? (
        <LoadFailed onRetry={() => void memories.refetch()} />
      ) : (
        <div className="flex flex-col gap-4">
          {GROUPS.map(({ kind, title, empty }) => {
            const list = memories.data.filter((m) => m.kind === kind);
            return (
              <div key={kind}>
                <h3 className="text-[13.5px] font-bold">{title}</h3>
                {list.length === 0 ? (
                  <p className="mt-1 text-[13px] text-muted">{empty}</p>
                ) : (
                  <ul className="mt-1 divide-y divide-line">
                    {list.map((m) => (
                      <MemoryRow key={m.id} memory={m} />
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Section>
  );
}

type Action = { type: "update"; patch: MemoryUpdate } | { type: "confirm" } | { type: "delete" };

function MemoryRow({ memory: m }: { memory: Memory }) {
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<"view" | "edit" | "delete">("view");
  const run = useMutation({
    mutationFn: async (action: Action) => {
      if (action.type === "update") await updateMemory(m.id, action.patch);
      else if (action.type === "confirm") await confirmMemory(m.id);
      else await deleteMemory(m.id);
    },
    onSuccess: () => setMode("view"),
    // 목록을 다시 읽을 때까지 버튼을 잠가, 옛 상태에서 두 번 누르지 않게 한다
    onSettled: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.memories }),
      queryClient.invalidateQueries({ queryKey: queryKeys.drafts.all }),
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals.all }),
    ]),
  });
  const inferred = m.kind === "inferred";
  const unconfirmed = inferred && !m.last_confirmed_at;
  const detail = [
    `기억 #${m.id}`,
    m.scope,
    inferred && m.sample_size ? `기록 ${m.sample_size}개 기준` : null,
    inferred ? (unconfirmed ? "아직 가설" : "확인함") : null,
  ].filter(Boolean);
  const link = "text-[12.5px] font-medium text-violet-deep underline disabled:opacity-50";

  return (
    <li className="py-2.5">
      {mode === "edit" ? (
        <EditForm
          initial={m.content}
          busy={run.isPending}
          onCancel={() => setMode("view")}
          onSubmit={(content) => run.mutate({ type: "update", patch: { content } })}
        />
      ) : (
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <p className={cn("[overflow-wrap:anywhere]", m.status === "off" && "text-faint")}>{m.content}</p>
            {detail.length > 0 ? <p className="mt-0.5 text-[12.5px] text-muted">{detail.join(" · ")}</p> : null}
            {mode === "delete" ? (
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <span className="text-[13px]">기억과 근거 참조를 지워요. 원본 대화는 남아요.</span>
                <button type="button" onClick={() => run.mutate({ type: "delete" })} disabled={run.isPending} className={btn.outline}>
                  {run.isPending ? "지우는 중…" : "지우기"}
                </button>
                <button type="button" onClick={() => setMode("view")} disabled={run.isPending} className={btn.ghost}>
                  취소
                </button>
              </div>
            ) : (
              <div className="mt-1 flex gap-3">
                {unconfirmed ? (
                  <button type="button" onClick={() => run.mutate({ type: "confirm" })} disabled={run.isPending} className={link}>
                    맞아요
                  </button>
                ) : null}
                <button type="button" onClick={() => setMode("edit")} disabled={run.isPending} className={link}>
                  수정
                </button>
                <button type="button" onClick={() => setMode("delete")} disabled={run.isPending} className={link}>
                  삭제
                </button>
              </div>
            )}
          </div>
          <Switch
            label={`추천에 사용: ${m.content}`}
            checked={m.status === "active"}
            disabled={run.isPending}
            onChange={(on) => run.mutate({ type: "update", patch: { status: on ? "active" : "off" } })}
          />
        </div>
      )}
      {run.isError ? <ErrorText>{run.error.message}</ErrorText> : null}
    </li>
  );
}

function EditForm({
  initial,
  busy,
  onCancel,
  onSubmit,
}: {
  initial: string;
  busy: boolean;
  onCancel: () => void;
  onSubmit: (content: string) => void;
}) {
  const [value, setValue] = useState(initial);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const content = value.trim();
    if (!content) return;
    if (content === initial) onCancel();
    else onSubmit(content);
  };
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-2">
      <textarea
        aria-label="기억 내용"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        rows={2}
        autoFocus
        className="w-full resize-none rounded-[12px] border border-line-strong bg-white px-3 py-2 text-[14px] text-ink focus:border-violet focus:outline-none focus:ring-3 focus:ring-violet/15"
      />
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !value.trim()} className={btn.primary}>
          {busy ? "저장하는 중…" : "저장"}
        </button>
        <button type="button" onClick={onCancel} disabled={busy} className={btn.ghost}>
          취소
        </button>
      </div>
    </form>
  );
}
