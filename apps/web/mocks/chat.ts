import { ApiError } from "@/lib/api/client";
import { formatMinutes } from "@/lib/format";
import { withObjectParticle } from "@/lib/navigation";
import { mockDb } from "@/mocks/db";
import {
  collectGoal,
  collectSemester,
  findDraft,
  findReceipt,
  FIRST_QUESTION,
  reviewSemester,
  runAction,
  saveReceipt,
  startGoal,
  type MockReply,
} from "@/mocks/onboarding";
import { createProposal } from "@/mocks/proposals";
import { computeLoadFigures, recordAvailability, recordProgress } from "@/mocks/tasks";
import type {
  ChatRequest,
  ChatResponse,
  ChatStartRequest,
  ChatStartResponse,
  Conversation,
  DraftState,
  ProposalChange,
  StoredMessage,
  Task,
  UiBlock,
} from "@/types/api";

/*
 * POST /chat Mock. 백엔드(B2)가 준비되기 전 화면 개발용이다.
 * 응답 형식과 예시 값은 docs/api-spec.md를 따른다.
 * 여기의 키워드 판별은 Mock 전용이다. 실제 의도 해석은 B2의 /chat이 한다 (가이드 §8).
 */

let conversationId: number | null = null;
let messageId = 30;
const failedOnce = new Set<string>();

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** 이번 화면에서 주고받은 메시지. 새로고침하면 사라진다 (실제 서버는 DB에 남는다) */
const stored: StoredMessage[] = [];

function store(role: StoredMessage["role"], content: string, ui_blocks: UiBlock[] = []): number {
  messageId += 1;
  stored.push({
    id: messageId,
    conversation_id: conversationId ?? 7,
    role,
    content,
    ui_blocks,
    created_at: new Date().toISOString(),
  });
  return messageId;
}

const weekTasks = () => mockDb().tasks.filter((t) => t.week_start === mockDb().weekStart);

/**
 * "이번 주 4시간밖에 없어" / "계획 조정해 줘" (api-spec "POST /proposals" 흐름).
 * 1) 시간을 말했으면 가용 시간부터 바로 기록한다(source=chat). 2) 쓸 수 있는 시간을 넘으면 작업 재배치만 담은 조정안을 만든다.
 * 조정안은 아직 반영 전이므로 "바꿨어요"라고 말하지 않는다 (가이드 §4.4).
 * 작업 고르기는 Mock 전용 단순 규칙: 남은 시간이 큰 시작 전 작업부터 미루기("줄여"라고 하면 예상 시간을 절반으로).
 */
function replanReply(text: string): MockReply {
  const db = mockDb();
  const week = db.weekStart;
  const hours = /(\d+)\s*시간\s*(밖에|만)/.exec(text);
  let prefix = "";
  if (hours) {
    recordAvailability(week, Number(hours[1]) * 60, "chat");
    prefix = `이번 주 가용 시간을 ${formatMinutes(Number(hours[1]) * 60)}으로 기록했어요. `;
  }

  const load = computeLoadFigures(week);
  if (load.usable_minutes === null) {
    return {
      content: "이번 주에 쓸 수 있는 시간을 알려 주면 그 안에 들어오도록 조정안을 만들어 볼게요.",
      ui_blocks: [],
      mascot: { state: "confused" },
    };
  }
  if (!load.overload_minutes) {
    return {
      content: `${prefix}지금 계획은 쓸 수 있는 시간 안에 들어와요. 바꿀 작업은 없어요.`,
      ui_blocks: [],
      mascot: { state: "together" },
    };
  }

  const shrink = /줄여/.test(text);
  const left = (t: Task) => Math.round((t.est_minutes * (100 - t.progress_percent)) / 100);
  const candidates = db.tasks
    .filter((t) => t.week_start === week && t.status === "todo")
    .sort((a, b) => left(b) - left(a));
  const changes: ProposalChange[] = [];
  let remaining = load.remaining_minutes;
  for (const t of candidates) {
    if (remaining <= load.usable_minutes) break;
    if (shrink) {
      const half = Math.max(15, Math.round(t.est_minutes / 2 / 15) * 15);
      changes.push({ task_id: t.id, action: "set_minutes", new_est_minutes: half });
      remaining -= t.est_minutes - half;
    } else {
      changes.push({ task_id: t.id, action: "postpone" });
      remaining -= left(t);
    }
  }
  if (changes.length === 0) {
    return {
      content: `${prefix}쓸 수 있는 시간을 ${formatMinutes(load.overload_minutes)} 넘었지만, 미룰 수 있는 시작 전 작업이 없어요. 어떤 작업을 줄일지 같이 정해 볼까요?`,
      ui_blocks: [],
      mascot: { state: "support" },
    };
  }

  const proposal = createProposal({
    week_start: week,
    reason: `${hours ? `이번 주 가용 시간이 ${formatMinutes(Number(hours[1]) * 60)}으로 줄어 ` : ""}배정 한도를 ${load.overload_minutes}분 초과함`,
    changes,
  });
  return {
    content: `${prefix}조정안을 만들었어요. 아직 아무것도 바꾸지 않았고, 승인하면 그때 반영할게요.`,
    ui_blocks: [{ type: "replan_card", ref: { proposal_id: proposal.id } }],
    mascot: { state: "adjust" },
  };
}

/**
 * 메시지에서 이번 주 작업을 찾는다 (Mock 전용 단순 규칙).
 * 1) 제목 전체가 들어 있거나(띄어쓰기 무시) 2) 제목의 두 글자 이상 단어가 2개 이상(한 단어 제목은 1개) 들어 있으면 그 작업.
 */
function matchWeekTask(text: string): Task | null {
  const squash = (v: string) => v.replace(/\s+/g, "");
  const tasks = weekTasks();
  const whole = tasks.find((t) => squash(text).includes(squash(t.title)));
  if (whole) return whole;

  let best: Task | null = null;
  let bestScore = 0;
  for (const t of tasks) {
    const words = t.title.split(" ").filter((w) => w.length >= 2);
    const score = words.filter((w) => text.includes(w)).length;
    if (score >= Math.min(2, words.length) && score > bestScore) {
      best = t;
      bestScore = score;
    }
  }
  return best;
}

function pickReply(message: string): MockReply {
  const text = message.replace(/\s+/g, " ").trim();

  const newMinutes = /예상 시간 (\d+)분으로 바꿔/.exec(text);
  const target = newMinutes && matchWeekTask(text);
  if (newMinutes && target) {
    const proposal = createProposal({
      week_start: mockDb().weekStart,
      reason: `${target.title} 예상 시간 변경 요청`,
      changes: [{ task_id: target.id, action: "set_minutes", new_est_minutes: Number(newMinutes[1]) }],
    });
    return {
      content: "예상 시간을 바꾸는 조정안을 만들었어요. 승인하면 그때 반영할게요.",
      ui_blocks: [{ type: "replan_card", ref: { proposal_id: proposal.id } }],
      mascot: { state: "adjust" },
    };
  }
  if (/시간 (바꾸|변경)/.test(text)) {
    // 예상 시간은 조정안(set_minutes) 승인으로만 바뀐다. 바로 바꿨다고 말하지 않는다 (가이드 §4.4).
    const task = matchWeekTask(text);
    return {
      content: task
        ? `${task.title}의 지금 예상 시간은 ${formatMinutes(task.est_minutes)}이에요. 얼마로 바꿀까요? 알려 주면 조정안으로 보여드리고, 승인하면 그때 반영할게요.`
        : "어떤 작업의 시간을 바꿀까요? 작업 이름과 원하는 시간을 알려 주세요.",
      ui_blocks: [],
      mascot: { state: task ? "thinking" : "confused" },
    };
  }
  if (/단계.*(수정|바꾸)/.test(text)) {
    // 단계 변경도 바로 반영하지 않고 확인을 받는다 (가이드 §4.5 "AI에게 이 단계 수정 요청")
    return {
      content: "어떻게 바꾸고 싶은지 알려 주세요. 단계 이름, 완료 기준, 몇 개월 차에 할지 중에서요. 바꾼 안을 먼저 보여드리고, 확인하면 그때 반영할게요.",
      ui_blocks: [],
      mascot: { state: "thinking" },
    };
  }
  if (/다음 (할 일|작업)|뭐 (하지|할까)/.test(text)) {
    const next = weekTasks().find((t) => t.status === "todo" || t.status === "partial");
    return next
      ? {
          content: `다음은 ${withObjectParticle(next.title)} 해 보면 좋겠어요.`,
          ui_blocks: [{ type: "task_card", ref: { task_id: next.id } }],
          mascot: { state: "together" },
        }
      : {
          content: "이번 주 작업은 모두 정리됐어요. 새로 할 일이 생기면 알려 주세요.",
          ui_blocks: [],
          mascot: { state: "rest" },
        };
  }

  if (/\d+\s*시간\s*(밖에|만)|계획 조정|조정해/.test(text)) {
    return replanReply(text);
  }
  const percentMatch = /절반|반쯤|(\d{1,3})\s*%/.exec(text);
  if (percentMatch) {
    const percent = percentMatch[1] ? Number(percentMatch[1]) : 50;
    const task = matchWeekTask(text);
    if (!task || percent < 1 || percent > 99) {
      return {
        content: "어떤 작업을 얼마나 했는지 알려줄래요? 예를 들어 \"유사 서비스 조사 절반 했어\"처럼 말해 주면 기록할게요.",
        ui_blocks: [],
        mascot: { state: "confused" },
      };
    }
    recordProgress(task.id, { status: "partial", percent, note: text });
    return {
      content: `${task.title} 진행률을 ${percent}%로 기록했어요. 남은 부분은 다음에 이어서 하면 돼요.`,
      ui_blocks: [{ type: "task_card", ref: { task_id: task.id } }],
      mascot: { state: "progress" },
    };
  }
  if (/^(끝냈어|다 했어|완료)$/.test(text)) {
    // 대상이 불명확하면 기록하지 않고 되묻는다 (service-policy 실행 기록 해석 규칙)
    const open = weekTasks().filter((t) => t.status === "todo" || t.status === "partial");
    return {
      content: open.length
        ? `어떤 작업을 끝냈어요? ${open.map((t) => t.title).join(", ")} 중에 알려 주세요.`
        : "이번 주 작업은 모두 완료로 기록돼 있어요. 다른 일을 끝냈다면 알려 주세요.",
      ui_blocks: [],
      mascot: { state: "confused" },
    };
  }
  if (/끝냈어|다 했어/.test(text)) {
    const task = matchWeekTask(text);
    if (!task) {
      return {
        content: "이번 주 작업에서 찾지 못했어요. 어떤 작업인지 이름으로 다시 알려줄래요?",
        ui_blocks: [],
        mascot: { state: "confused" },
      };
    }
    if (task.status === "done") {
      return {
        content: `${withObjectParticle(task.title)} 이미 완료로 기록해 두었어요. 같은 완료라 도토리는 다시 주지 않아요.`,
        ui_blocks: [{ type: "task_card", ref: { task_id: task.id } }],
        mascot: null,
      };
    }
    recordProgress(task.id, { status: "done", note: text });
    return {
      content: `${withObjectParticle(task.title)} 완료로 기록했어요.`,
      ui_blocks: [{ type: "task_card", ref: { task_id: task.id } }],
      mascot: { state: "recorded" },
    };
  }
  if (/^못 했어$/.test(text)) {
    // 대상·사유가 없으면 지어내지 않고 되묻는다 (service-policy 실행 기록 해석 규칙)
    return {
      content: "괜찮아요. 어떤 작업을 못 했는지 알려줄래요? 이유가 있다면 같이 말해 줘도 좋아요.",
      ui_blocks: [],
      mascot: { state: "confused" },
    };
  }
  if (/못 했어|피곤/.test(text)) {
    return {
      content: "괜찮아요. 말씀하신 사유를 그대로 남겨둘게요. 이번 주는 좀 바빴나 봐요. 같이 조정해 볼까요?",
      ui_blocks: [],
      mascot: { state: "rest" },
    };
  }
  if (/회고/.test(text)) {
    return {
      content: "이번 주를 함께 돌아봐요. 회고 화면에서 기록을 보고, 가장 기억에 남는 일이나 막혔던 점을 편하게 말해 주세요.",
      ui_blocks: [{ type: "review_panel", ref: { week_start: mockDb().weekStart } }],
      mascot: { state: "review" },
    };
  }
  return {
    content: "알려줘서 고마워요. 이번 주 계획에 반영할 게 있으면 편하게 말해 주세요.",
    ui_blocks: [],
    mascot: null,
  };
}

/**
 * 지난 대화 이어보기 확인용: /chat?mock=history 로 열면 저장된 대화가 있는 상태로 시작한다.
 * 실제 서버는 DB에 저장된 최근 대화를 돌려준다.
 */
function seedHistory() {
  if (conversationId !== null || typeof window === "undefined") return;
  if (new URLSearchParams(window.location.search).get("mock") !== "history") return;
  conversationId = 7;
  store("user", "유사 서비스 조사 절반 했어");
  store("assistant", "유사 서비스 조사 진행률을 50%로 기록했어요. 남은 부분은 다음에 이어서 하면 돼요.", [
    { type: "task_card", ref: { task_id: 2 } },
  ]);
  store("user", "다음 할 일 알려줘");
  store("assistant", "다음은 주제 후보 3개 정리를 해 보면 좋겠어요.", [{ type: "task_card", ref: { task_id: 1 } }]);
}

/** GET /conversations */
export async function mockGetConversations(): Promise<Conversation[]> {
  await sleep(150);
  seedHistory();
  if (conversationId === null) return [];
  const at = stored.at(-1)?.created_at ?? new Date().toISOString();
  return [{ id: conversationId, title: stored.find((m) => m.role === "user")?.content ?? null, created_at: at, updated_at: at }];
}

/** GET /conversations/{id}/messages */
export async function mockGetMessages(id: number): Promise<StoredMessage[]> {
  await sleep(150);
  if (id !== conversationId) throw new ApiError(404, "대화를 찾을 수 없습니다.");
  return structuredClone(stored);
}

/** GET /conversations/{id}/drafts/{draft_id} */
export async function mockGetDraft(id: number, draftId: string): Promise<DraftState> {
  await sleep(150);
  if (id !== conversationId) throw new ApiError(404, "대화를 찾을 수 없습니다.");
  return structuredClone(findDraft(draftId));
}

/** POST /chat/start — 학기가 없으면 AI가 먼저 묻는다. 이미 물었으면 새로 만들지 않는다 */
export async function mockStartChat(req: ChatStartRequest): Promise<ChatStartResponse> {
  await sleep(200);
  conversationId = req.conversation_id ?? conversationId ?? 7;
  if (mockDb().semester || stored.some((m) => m.content === FIRST_QUESTION)) {
    return { conversation_id: conversationId, assistant_message: null };
  }
  const message_id = store("assistant", FIRST_QUESTION);
  return {
    conversation_id: conversationId,
    assistant_message: { conversation_id: conversationId, message_id, content: FIRST_QUESTION, ui_blocks: [] },
  };
}

function reply(req: ChatRequest): MockReply {
  if (req.action) return runAction(req.action);
  const semester = mockDb().semester;
  if (!semester) return collectSemester(req.message);
  if (/학기 정보.*(수정|변경|확인)/.test(req.message)) return reviewSemester(semester);
  const labeled = /^(목표|완료 기준|기한)\s*[:：]/.test(req.message.trim());
  if (!labeled && /목표.*(추가|세우|정하|만들)/.test(req.message)) return startGoal();
  // 목표를 정리하는 중에도 작업 보고·조정 요청은 따로 처리한다
  if (!labeled && /끝냈어|못 했어|조정|회고|할 일/.test(req.message)) return pickReply(req.message);
  return collectGoal(req.message) ?? pickReply(req.message);
}

export async function mockPostChat(req: ChatRequest): Promise<ChatResponse> {
  await sleep(600 + Math.random() * 600);

  // 오류 화면 확인용: "오류 테스트"는 항상 실패, "한 번 실패"는 처음 한 번만 실패한다.
  if (req.message.includes("오류 테스트")) {
    throw new ApiError(500, "응답을 완료하지 못했습니다.");
  }
  if (req.message.includes("한 번 실패") && !failedOnce.has(req.message)) {
    failedOnce.add(req.message);
    throw new ApiError(0, "서버에 연결하지 못했어요. 네트워크를 확인해 주세요.");
  }

  const receipt = req.action && findReceipt(req.action);
  if (receipt) return structuredClone(receipt);

  conversationId = req.conversation_id ?? conversationId ?? 7;
  const answer = reply(req);
  store("user", req.message);
  const message_id = store("assistant", answer.content, answer.ui_blocks);
  const res: ChatResponse = { conversation_id: conversationId, message_id, ...answer };
  if (req.action) saveReceipt(req.action, res);
  return structuredClone(res);
}
