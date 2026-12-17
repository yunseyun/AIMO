"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { AUTH_REQUIRED } from "@/lib/config";
import { cn } from "@/lib/cn";
import { supabase } from "@/lib/supabase";
import { useToolsStore, type Note } from "@/stores/tools-store";

const NO_NOTES: Note[] = [];
const titleOf = (note: Note) => note.text.trim().split("\n")[0] || "새 메모";
const newNote = (): Note => ({ id: crypto.randomUUID(), text: "" });

/** 메모장. 로그인한 사람을 확인한 뒤 그 사람의 메모만 보여준다 */
export function MemoTool() {
  const [owner, setOwner] = useState<string | null>(AUTH_REQUIRED ? null : "mock");
  useEffect(() => {
    if (!AUTH_REQUIRED) return;
    let alive = true;
    void supabase()
      .auth.getSession()
      .then(({ data }) => alive && setOwner(data.session?.user.id ?? null));
    return () => {
      alive = false;
    };
  }, []);
  return owner ? <Notes owner={owner} /> : <p className="text-[13.5px] text-muted">메모를 불러오는 중이에요…</p>;
}

function Notes({ owner }: { owner: string }) {
  const notes = useToolsStore((s) => s.notes[owner] ?? NO_NOTES);
  const setNotes = useToolsStore((s) => s.setNotes);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const note = notes.find((n) => n.id === selectedId) ?? notes[0];

  const select = (id: string | null) => {
    setSelectedId(id);
    setConfirming(false);
  };
  const write = (text: string) => {
    setConfirming(false);
    // 첫 글자를 쓸 때 메모가 생긴다
    if (!note) return setNotes(owner, [{ ...newNote(), text }]);
    setNotes(
      owner,
      notes.map((n) => (n.id === note.id ? { ...n, text } : n)),
    );
  };
  const add = () => {
    // 빈 메모가 있으면 새로 만들지 않고 그 메모로 간다
    const blank = notes.find((n) => !n.text.trim());
    if (blank) return select(blank.id);
    const created = newNote();
    setNotes(owner, [created, ...notes]);
    select(created.id);
  };
  const remove = () => {
    if (!note) return;
    if (note.text.trim() && !confirming) return setConfirming(true);
    setNotes(
      owner,
      notes.filter((n) => n.id !== note.id),
    );
    select(null);
  };

  return (
    <div>
      <div className="mb-2 flex items-center gap-1.5">
        <div className="flex min-w-0 flex-1 gap-1.5 overflow-x-auto py-0.5 [scrollbar-width:thin]">
          {notes.map((n) => (
            <button
              key={n.id}
              type="button"
              aria-pressed={n.id === note?.id}
              onClick={() => select(n.id)}
              className={cn(
                "max-w-[110px] flex-none truncate rounded-full border px-3 py-1 text-[12.5px]",
                n.id === note?.id ? "border-lav bg-lav-soft font-bold text-violet-deep" : "border-line bg-card text-muted hover:text-ink",
              )}
            >
              {titleOf(n)}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={add}
          aria-label="새 메모"
          className="grid size-8 flex-none place-items-center rounded-full border border-lav text-violet-deep hover:bg-lav-soft/45"
        >
          <Plus size={16} strokeWidth={2} aria-hidden="true" />
        </button>
      </div>
      {/* 첫 글자에 메모가 생겨도 입력칸은 그대로 둔다 (다시 만들면 커서와 한글 조합이 끊긴다) */}
      <textarea
        key={selectedId ?? "first"}
        autoFocus
        value={note?.text ?? ""}
        onChange={(e) => write(e.target.value)}
        aria-label="메모 내용"
        placeholder="떠오른 생각을 적어 두세요"
        className="block h-[190px] w-full resize-none rounded-sm border border-line-strong bg-milk px-3 py-2.5 text-[14.5px] outline-none placeholder:text-faint focus:border-violet focus:bg-card"
      />
      <div className="mt-2 flex min-h-7 items-center gap-2 text-[12px] text-muted">
        <p className="flex-1">{confirming ? "이 메모를 지울까요?" : "자동 저장 · 이 브라우저에만 남아요"}</p>
        {confirming ? (
          <button type="button" onClick={() => setConfirming(false)} className="rounded-full px-2 py-1 hover:text-ink">
            취소
          </button>
        ) : null}
        {note ? (
          <button
            type="button"
            onClick={remove}
            className={cn(
              "inline-flex items-center gap-1 rounded-full px-2 py-1",
              confirming ? "bg-pink-bg font-bold text-pink-ink" : "hover:text-ink",
            )}
          >
            <Trash2 size={14} strokeWidth={1.8} aria-hidden="true" />
            지우기
          </button>
        ) : null}
      </div>
    </div>
  );
}
