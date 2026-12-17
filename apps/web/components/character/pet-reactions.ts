import type { PetPose } from "@/components/character/pet-motion";

/*
 * 다람쥐 반응 (가이드 §6.4~6.5). 서버에 실제로 기록된 뒤에만 부른다 (character-guide: 수치와 사실이 먼저).
 * 화면 곳곳에서 petReact()로 알리면 PetLane이 받아 포즈와 말풍선을 보여준다. 캐릭터를 끄면 듣는 곳이 없어 무시된다.
 */

export interface Reaction {
  pose: PetPose;
  text: string;
}

const REACTIONS = {
  done: [
    { pose: "didit", text: "해냈다!" },
    { pose: "excited", text: "한 걸음씩!" },
  ],
  partial: [{ pose: "step", text: "한 걸음씩!" }],
  support: [{ pose: "takerest", text: "조금 쉬어가도 돼!" }],
  replan: [{ pose: "replan", text: "같이 조정해볼까?" }],
  approved: [{ pose: "together", text: "같이 하자!" }],
  goal_draft: [{ pose: "plan", text: "계획을 세워 봤어!" }],
  goal_saved: [{ pose: "flag", text: "목표 정하기!" }],
  goal_done: [{ pose: "trophy", text: "목표 달성!" }],
  review: [{ pose: "check", text: "성과 확인하기!" }],
  confused: [{ pose: "hmm", text: "음...?" }],
  /** 먹이주기. 실제로 차감된 뒤에만 먹는다 */
  fed: [
    { pose: "love", text: "냠냠! 고마워!" },
    { pose: "excited", text: "맛있다!" },
    { pose: "fight", text: "힘이 난다!" },
  ],
  no_acorn: [{ pose: "wave", text: "도토리는 할 일을 마치면 생겨!" }],
  feed_failed: [{ pose: "hmm", text: "잘 안 됐어. 조금 뒤에 다시 줄래?" }],
  /** 서버에 먹이주기 API가 아직 없을 때 */
  feed_unavailable: [{ pose: "wave", text: "먹이주기는 준비 중이야!" }],
  /** 타임어택 시작·끝 */
  time_start: [{ pose: "fight", text: "파이팅!" }],
  time_up: [{ pose: "didit", text: "시간 끝! 수고했어!" }],
  /** 쓰다듬기 (클릭) */
  poke: [
    { pose: "excited", text: "신난다!" },
    { pose: "love", text: "좋아!" },
    { pose: "fight", text: "파이팅!" },
    { pose: "wave", text: "같이 하자!" },
    { pose: "partner", text: "든든한 동반자!" },
  ],
  /** 끌어서 길에 내려놓음 */
  dropped: [
    { pose: "heok", text: "깜짝이야!" },
    { pose: "excited", text: "여기 좋다!" },
    { pose: "wave", text: "여기서 놀게!" },
  ],
  /** 방석에 내려놓음 */
  home: [{ pose: "sit", text: "여기가 내 자리!" }],
} as const satisfies Record<string, readonly Reaction[]>;

export type PetEvent = keyof typeof REACTIONS;

export function reactionFor(event: PetEvent): Reaction {
  const options: readonly Reaction[] = REACTIONS[event];
  return options[Math.floor(Math.random() * options.length)];
}

const listeners = new Set<(reaction: Reaction) => void>();

export function petReact(event: PetEvent) {
  const reaction = reactionFor(event);
  listeners.forEach((fn) => fn(reaction));
}

export function onPetReact(fn: (reaction: Reaction) => void): () => void {
  listeners.add(fn);
  return () => void listeners.delete(fn);
}

/** 서버가 준 캐릭터 상태 → 반응. 모르는 상태는 무시한다 */
const MASCOT_EVENTS: Record<string, PetEvent> = {
  recorded: "done",
  progress: "partial",
  support: "support",
  rest: "support",
  adjust: "replan",
  confused: "confused",
  goal_done: "goal_done",
};

/** AI 답변을 보고 반응한다. 카드가 있으면 카드가 먼저다 */
export function petReactToChat(blocks: { type: string; ref: object }[], mascotState?: string) {
  const status = (type: string) => {
    const block = blocks.find((b) => b.type === type);
    return block && ("status" in block.ref ? block.ref.status : "shown");
  };
  if (status("replan_card")) return petReact("replan");
  if (status("goal_card") === "saved") return petReact("goal_saved");
  if (status("goal_card") === "pending") return petReact("goal_draft");
  if (mascotState && Object.hasOwn(MASCOT_EVENTS, mascotState)) petReact(MASCOT_EVENTS[mascotState]);
}
