import { useState } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { btn } from "@/components/common/button-styles";
import { GoalDraftCard } from "@/components/chat/cards/GoalDraftCard";
import { GoalLinkCard } from "@/components/chat/cards/GoalLinkCard";
import { ReplanCard } from "@/components/chat/cards/ReplanCard";
import { SemesterCard } from "@/components/chat/cards/SemesterCard";
import { TaskCard } from "@/components/chat/cards/TaskCard";
import { MemorySection } from "@/components/settings/MemorySection";
import type { UiBlock } from "@/types/api";

/*
 * AI가 보낸 UI 블록을 미리 만든 컴포넌트로 그린다 (UI 데이터 계약, architecture.md).
 * 자유 HTML은 렌더링하지 않는다. 카드 데이터는 ref의 ID로 서버에서 다시 조회한다.
 *
 * 각 카드(task_card, replan_card …)는 이후 단계에서 하나씩 붙인다.
 * 아직 없는 카드는 개발 모드에서만 자리 표시를 보여주고, 배포 화면에서는 그리지 않는다.
 */
interface UiBlocksProps {
  blocks: UiBlock[];
  /** 카드에서 채팅으로 이어서 말하기 */
  onAsk: (text: string) => void;
  /** AI 답을 기다리는 중 */
  chatBusy: boolean;
  /** 이 작업 카드 아래에 보상 카드를 붙일지 (대화에서 그 작업의 가장 최근 카드만) */
  showReward: (taskId: number) => boolean;
}

/** 한 답변에 먼저 보여줄 작업 카드 수. 계획을 저장하면 모든 작업 카드가 한꺼번에 온다 */
const TASK_CARDS_SHOWN = 2;

export function UiBlocks({ blocks, onAsk, chatBusy, showReward }: UiBlocksProps) {
  const [showAll, setShowAll] = useState(false);
  if (blocks.length === 0) return null;

  const tasks = blocks.filter((b) => b.type === "task_card");
  const hidden = showAll ? [] : tasks.slice(TASK_CARDS_SHOWN);
  return (
    <>
      {blocks.map((block, i) => {
        if (block.type === "task_card" && hidden.includes(block)) return null;
        const key = `${block.type}-${i}`;
        switch (block.type) {
          case "task_card":
            return (
              <TaskCard
                key={key}
                taskId={block.ref.task_id}
                progressEventId={block.ref.progress_event_id}
                onAsk={onAsk}
                chatBusy={chatBusy}
                showReward={showReward(block.ref.task_id)}
              />
            );
          case "replan_card":
            return <ReplanCard key={key} proposalId={block.ref.proposal_id} onAsk={onAsk} chatBusy={chatBusy} />;
          case "semester_card":
            // 확정·취소 결과 카드는 따로 그리지 않는다. 위의 확인 카드가 최신 상태로 바뀌고, 결과는 답변 문구에 있다.
            return block.ref.status === "pending" ? <SemesterCard key={key} data={block.ref} /> : null;
          case "goal_card":
            if (block.ref.draft_id === undefined) return <GoalLinkCard key={key} goalId={block.ref.goal_id} />;
            return block.ref.status === "pending" ? <GoalDraftCard key={key} data={block.ref} /> : null;
          case "roadmap":
            return <GoalLinkCard key={key} goalId={block.ref.goal_id} />;
          case "memory_panel":
            return (
              <details key={key} className="rounded-md border border-line bg-card px-4 py-3">
                <summary className="cursor-pointer text-sm font-medium">AI가 알게 된 나 · 기억 관리</summary>
                <div className="mt-3"><MemorySection /></div>
                <Link href="/settings" className={`${btn.ghost} mt-2`}>설정에서 기억 관리</Link>
              </details>
            );
          case "review_panel":
            return (
              <Link key={key} href="/review" className={`${btn.outline} self-start`}>
                회고 화면 보기
                <ChevronRight size={15} aria-hidden="true" />
              </Link>
            );
          default:
            return <PendingCard key={key} block={block} />;
        }
      })}
      {hidden.length > 0 ? (
        <button type="button" onClick={() => setShowAll(true)} className={`${btn.ghost} self-start`}>
          작업 {hidden.length}개 더 보기
        </button>
      ) : null}
    </>
  );
}

function PendingCard({ block }: { block: UiBlock }) {
  if (process.env.NODE_ENV !== "development") return null;
  return (
    <div className="rounded-md border border-dashed border-line-strong bg-card px-4 py-3 text-[12.5px] text-muted">
      <span className="rounded-full bg-pending-bg px-2 py-0.5 text-[11px]">개발용</span>{" "}
      <code>{block.type}</code> 카드 자리 · <code>{JSON.stringify(block.ref)}</code>
    </div>
  );
}
