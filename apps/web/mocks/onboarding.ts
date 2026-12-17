import { ApiError } from "@/lib/api/client";
import { addDays, mondayOf, todaySeoul } from "@/lib/week";
import { mockDb } from "@/mocks/db";
import { computeLoadFigures } from "@/mocks/tasks";
import type {
  ChatAction,
  ChatResponse,
  DraftState,
  GoalDraftCard,
  Semester,
  SemesterChanges,
  Task,
  UiBlock,
} from "@/types/api";

/*
 * 채팅 온보딩 Mock (docs/chat-integration-handoff.md, apps/api conversation_service).
 * 초안은 확정 action을 받을 때만 저장한다. 대화마다 pending 초안은 하나뿐이고, 새 카드를 만들면 이전 초안은 superseded가 된다.
 * 문장 해석은 Mock 전용 단순 규칙이다. 실제 해석은 B2의 /chat이 한다.
 */

export type MockReply = Omit<ChatResponse, "conversation_id" | "message_id">;

export const FIRST_QUESTION =
  "안녕하세요! 이번 학기나 방학의 이름과 시작일·종료일을 알려주세요. 연도도 함께 알려주시면 정확히 설정할 수 있어요.";

type SemesterFields = Required<SemesterChanges>;

interface SemesterDraft extends DraftState {
  kind: "semester";
  mode: "create" | "reuse" | "update";
  semesterId: number | null;
  values: SemesterFields;
}

interface GoalDraft extends DraftState {
  kind: "goal";
  card: GoalDraftCard;
  planVersion: number;
}

const drafts = new Map<string, SemesterDraft | GoalDraft>();
/** 확정·취소 결과. 같은 요청을 다시 보내면 처음 답변을 돌려준다 */
const receipts = new Map<string, ChatResponse>();
let collected: Partial<SemesterFields> = {};
let seq = 0;

/** 없는 날짜(2월 30일 등)는 버린다 */
function toDate(y: string, m: string, d: string): string | null {
  const iso = `${y}-${m.padStart(2, "0")}-${d.padStart(2, "0")}`;
  const t = Date.parse(`${iso}T00:00:00Z`);
  return !Number.isNaN(t) && new Date(t).toISOString().slice(0, 10) === iso ? iso : null;
}

const DATE_RE = /(\d{4})(?:년\s*|[-./])(\d{1,2})(?:월\s*|[-./])(\d{1,2})일?/g;

function extractSemester(text: string): Partial<SemesterFields> {
  const dates = [...text.matchAll(DATE_RE)].map((m) => toDate(m[1], m[2], m[3])).filter((d) => d !== null);
  const found: Partial<SemesterFields> = {};
  const name = /(?:이름\s*[:：]\s*([^\n,;]+))|((?:\d{4}\S*\s+)?[^\s,\d]*(?:\d학기|학기|방학))/.exec(text.replace(DATE_RE, " "));
  if (name) found.name = (name[1] ?? name[2]).trim();
  if (dates.length >= 2) [found.start_date, found.end_date] = dates;
  else if (dates.length === 1) {
    const isEnd = /종료|까지/.test(text) || (collected.start_date && !/시작|부터/.test(text));
    found[isEnd ? "end_date" : "start_date"] = dates[0];
  }
  return found;
}

function supersedePending() {
  for (const d of drafts.values()) if (d.status === "pending") d.status = "superseded";
}

function semesterCard(values: SemesterFields, mode: SemesterDraft["mode"], semesterId: number | null): UiBlock {
  supersedePending();
  const draft_id = `s-mock-${++seq}`;
  drafts.set(draft_id, { draft_id, kind: "semester", status: "pending", result: null, mode, semesterId, values });
  return { type: "semester_card", ref: { draft_id, status: "pending", mode, semester_id: semesterId, ...values } };
}

/** 학기가 없을 때: 이름·시작일·종료일이 모일 때까지 묻고, 다 모이면 확인 카드를 보여준다 */
export function collectSemester(text: string): MockReply {
  collected = { ...collected, ...extractSemester(text) };
  const missing = [
    collected.name ? null : "학기 이름",
    collected.start_date ? null : "시작일",
    collected.end_date ? null : "종료일",
  ].filter(Boolean);
  if (missing.length > 0) {
    return { content: `${missing.join(", ")}을 알려주세요. 날짜에는 연도·월·일을 모두 포함해 주세요.`, ui_blocks: [] };
  }
  const values = collected as SemesterFields;
  if (values.end_date < values.start_date) {
    return { content: "종료일이 시작일보다 빠르거나 입력이 올바르지 않아요. 학기 기간을 다시 알려주세요.", ui_blocks: [] };
  }
  if (values.end_date < todaySeoul()) {
    return { content: "이미 종료된 기간이에요. 관리할 학기의 종료일을 다시 알려주세요.", ui_blocks: [] };
  }
  return {
    content: "학기 정보를 정리했어요. 기간이 맞는지 확인해 주세요. 아직 저장되지 않은 초안이에요.",
    ui_blocks: [semesterCard(values, "create", null)],
  };
}

/** "학기 정보 수정" — 등록된 학기를 카드로 다시 보여준다 */
export function reviewSemester(semester: Semester): MockReply {
  const { id, name, start_date, end_date } = semester;
  return {
    content: "등록된 학기 정보예요. 달라진 항목만 카드에서 수정하거나 그대로 확정해 주세요.",
    ui_blocks: [semesterCard({ name, start_date, end_date }, "reuse", id)],
  };
}

/* ───── 목표 ───── */

interface GoalFields {
  title?: string;
  criteria?: string;
  /** undefined 아직 안 물음 · null 미정 */
  deadline?: string | null;
}

/** 정리 중인 목표. null이면 목표 대화 중이 아니다 */
let goal: GoalFields | null = null;

/** 새 목표 이야기를 시작한다 */
export function startGoal(): MockReply {
  goal = {};
  return ask("어떤 목표인지 한 문장으로 알려주세요. 예: 토익 800점 만들기");
}

const ask = (content: string): MockReply => ({ content, ui_blocks: [], mascot: { state: "goal_setting" } });

/**
 * 목표 → 완료 기준 → 기한을 차례로 묻고, 다 모이면 확인 카드를 보여준다. 목표 대화 중이 아니면 null.
 * "목표: …", "완료 기준: …", "기한: …"처럼 쓰면 그 항목을 고친다.
 */
export function collectGoal(text: string): MockReply | null {
  const field = /^(목표|완료 기준|기한)\s*[:：]\s*(.+)$/.exec(text.trim());
  if (!goal && !field) return null;
  goal ??= {};
  const value = (field?.[2] ?? text).trim();
  if (/^계획 다시/.test(value)) return goalReply();
  const key = field?.[1] ?? (!goal.title ? "목표" : !goal.criteria ? "완료 기준" : "기한");
  if (key === "목표") goal.title = value;
  else if (key === "완료 기준") goal.criteria = value;
  else {
    const m = [...value.matchAll(DATE_RE)][0];
    const date = m ? toDate(m[1], m[2], m[3]) : null;
    if (!date && !/미정|없|몰라|모르/.test(value)) return ask("기한은 2027-02-15처럼 적거나, 아직 없으면 미정이라고 알려주세요.");
    if (date && date < todaySeoul()) return ask("이미 지난 날짜예요. 기한을 다시 알려주세요.");
    goal.deadline = date;
  }
  return goalReply();
}

function goalReply(): MockReply {
  if (!goal?.title) return ask("어떤 목표인지 한 문장으로 알려주세요.");
  if (!goal.criteria) return ask("무엇이 되면 이 목표를 이뤘다고 할 수 있을까요? 완료 기준을 알려주세요.");
  if (goal.deadline === undefined) return ask("언제까지 이루고 싶어요? 아직 정하지 않았다면 미정이라고 해도 괜찮아요.");
  return {
    content: "목표와 계획 초안이에요. 아직 저장하지 않았어요. 확인하고 확정해 주세요.",
    ui_blocks: [goalCard(goal.title, goal.criteria, goal.deadline)],
    mascot: { state: "idea" },
  };
}

function goalCard(title: string, criteria: string, deadline: string | null): UiBlock {
  supersedePending();
  const semester = mockDb().semester!;
  const today = todaySeoul();
  const monday = mondayOf(semester.start_date > today ? semester.start_date : today);
  const weeks = [monday, addDays(monday, 7)].filter((w) => w <= semester.end_date);
  const tasks = [
    { title: "필요한 것 정리하기", est_minutes: 60, done_criteria: "할 일 목록 5개 작성", milestone_index: 0, week_start: weeks[0] },
    { title: "하루 실천 계획 세우기", est_minutes: 30, done_criteria: "요일별 시간표 작성", milestone_index: 0, week_start: weeks[0] },
    ...(weeks[1]
      ? [{ title: "첫 결과물 만들기", est_minutes: 120, done_criteria: "초안 1개 완성", milestone_index: 0, week_start: weeks[1] }]
      : []),
  ];
  const weekly_load = weeks.map((week_start) => {
    const added = tasks.filter((t) => t.week_start === week_start);
    const asTasks = added.map((t) => ({ ...t, status: "todo", progress_percent: 0 }) as unknown as Task);
    return {
      week_start,
      availability_confirmed: mockDb().availability[week_start]?.confirmed ?? null,
      new_minutes: added.reduce((sum, t) => sum + t.est_minutes, 0),
      ...computeLoadFigures(week_start, [...mockDb().tasks, ...asTasks]),
    };
  });
  const confirmation_requirements = weekly_load.flatMap((w) =>
    w.availability_confirmed !== true
      ? [`${w.week_start} 주의 가용 시간을 확인해 주세요.`]
      : w.feasible
        ? []
        : [`${w.week_start} 주의 작업량이 가용 시간을 초과해요.`],
  );
  const draft_id = `d-mock-${++seq}`;
  const card: GoalDraftCard = {
    draft_id,
    status: "pending",
    semester_id: semester.id,
    goals: [
      {
        title,
        description: null,
        completion_criteria: criteria,
        deadline,
        milestones: [
          { title: "준비와 첫 결과물", month_index: 1, completion_criteria: "첫 결과물 1개 완성" },
          { title: "마무리와 점검", month_index: 2, completion_criteria: criteria },
        ],
        tasks,
      },
    ],
    confirmable: confirmation_requirements.length === 0,
    confirmation_requirements,
    weekly_load,
    priorities: [null],
    notes: [],
    change_suggestions: [],
  };
  drafts.set(draft_id, { draft_id, kind: "goal", status: "pending", result: null, card, planVersion: mockDb().planVersion });
  return { type: "goal_card", ref: structuredClone(card) };
}

/** 확정: 목표·단계·작업을 한 번에 저장하고, 로드맵과 작업 카드를 돌려준다 */
function saveGoals(draft: GoalDraft): MockReply {
  const db = mockDb();
  if (draft.planVersion !== db.planVersion) {
    throw new ApiError(409, "학기 또는 가용 시간·기존 계획이 변경되었습니다. 계획을 다시 생성해 주세요.");
  }
  if (!draft.card.confirmable) throw new ApiError(409, draft.card.confirmation_requirements.join(" "));
  const nextId = (list: { id: number }[]) => Math.max(0, ...list.map((x) => x.id)) + 1;
  const goal_ids: number[] = [];
  const task_ids: number[] = [];
  for (const { milestones, tasks, ...fields } of draft.card.goals) {
    const goal_id = nextId(db.goals);
    goal_ids.push(goal_id);
    db.goals.push({ id: goal_id, semester_id: draft.card.semester_id, status: "active", ...fields });
    const milestoneIds = milestones.map((m) => {
      const id = nextId(db.milestones);
      db.milestones.push({ id, goal_id, status: "todo", ...m });
      return id;
    });
    for (const t of tasks) {
      const id = nextId(db.tasks);
      task_ids.push(id);
      db.tasks.push({
        id,
        goal_id,
        milestone_id: t.milestone_index === null ? null : milestoneIds[t.milestone_index],
        title: t.title,
        est_minutes: t.est_minutes,
        done_criteria: t.done_criteria ?? "",
        week_start: t.week_start,
        status: "todo",
        progress_percent: 0,
      });
    }
  }
  db.planVersion++;
  Object.assign(draft, { status: "saved", result: { goal_ids } });
  goal = null;
  return {
    content: "목표와 계획을 저장했어요! 이번 주 작업부터 함께 시작해 볼까요?",
    ui_blocks: [
      { type: "goal_card", ref: { draft_id: draft.draft_id, status: "saved", goal_ids } },
      ...goal_ids.map((goal_id): UiBlock => ({ type: "roadmap", ref: { goal_id } })),
      ...task_ids.map((task_id): UiBlock => ({ type: "task_card", ref: { task_id } })),
    ],
    mascot: { state: "together" },
  };
}

export function findDraft(draftId: string): DraftState {
  const d = drafts.get(draftId);
  if (!d) throw new ApiError(404, "온보딩 초안을 찾을 수 없습니다.");
  return { draft_id: d.draft_id, kind: d.kind, status: d.status, result: d.result };
}

/** 이미 처리한 확정·취소를 다시 보냈으면 처음 답변 */
export const findReceipt = (action: ChatAction) => receipts.get(`${action.type}:${action.draft_id}`);
export const saveReceipt = (action: ChatAction, res: ChatResponse) => {
  if (action.type.startsWith("confirm") || action.type === "reject_onboarding_draft") {
    receipts.set(`${action.type}:${action.draft_id}`, res);
  }
};

export function runAction(action: ChatAction): MockReply {
  const draft = drafts.get(action.draft_id);
  if (!draft || draft.status !== "pending") {
    throw new ApiError(409, "현재 처리 가능한 초안이 아닙니다. 최신 카드를 확인해 주세요.");
  }
  if (draft.kind === "goal") return runGoalAction(action, draft);
  const db = mockDb();
  switch (action.type) {
    case "confirm_semester_draft": {
      const id = draft.semesterId ?? 3;
      db.semester = { id, ...draft.values };
      Object.assign(draft, { status: "saved", result: { semester_id: id } });
      collected = {};
      if (draft.mode === "create") goal = {};
      return {
        content:
          draft.mode === "create"
            ? "학기 정보를 저장했어요. 이번 학기나 방학에 이루고 싶은 목표를 알려주세요!"
            : "학기 정보를 확인했어요. 기존 목표는 유지할게요. 새로운 목표가 있다면 알려주세요!",
        ui_blocks: [{ type: "semester_card", ref: { draft_id: draft.draft_id, status: "saved", semester_id: id } }],
      };
    }
    case "revise_semester_draft": {
      const values = { ...draft.values, ...action.changes };
      if (!values.name || values.end_date < values.start_date) {
        throw new ApiError(409, "학기 정보 또는 기간이 올바르지 않습니다.");
      }
      if (values.end_date < todaySeoul()) throw new ApiError(409, "이미 종료된 기간으로 변경할 수 없습니다.");
      if (draft.mode === "create") collected = values;
      return {
        content: "수정한 학기 초안이에요. 아직 저장하지 않았어요. 확인 후 확정해 주세요.",
        ui_blocks: [semesterCard(values, draft.mode === "create" ? "create" : "update", draft.semesterId)],
      };
    }
    case "reject_onboarding_draft":
      draft.status = "rejected";
      collected = {};
      return {
        content: "학기 초안을 취소했어요. 이미 저장된 학기 정보는 변경하지 않았어요.",
        ui_blocks: [{ type: "semester_card", ref: { draft_id: draft.draft_id, status: "rejected" } }],
      };
    default:
      throw new ApiError(409, "현재 처리 가능한 초안이 아닙니다. 최신 카드를 확인해 주세요.");
  }
}

function runGoalAction(action: ChatAction, draft: GoalDraft): MockReply {
  switch (action.type) {
    case "confirm_goal_draft":
      return saveGoals(draft);
    case "revise_goal_draft":
      draft.status = "superseded";
      return ask(
        "목표나 계획에서 수정하고 싶은 부분을 알려주세요. 기존 초안은 확정할 수 없어요. (연습용 AI는 \"완료 기준: …\"처럼 적으면 알아들어요)",
      );
    case "reject_onboarding_draft":
      draft.status = "rejected";
      goal = null;
      return {
        content: "목표 초안을 취소했어요. 저장된 목표는 그대로예요.",
        ui_blocks: [{ type: "goal_card", ref: { draft_id: draft.draft_id, status: "rejected" } }],
      };
    default:
      throw new ApiError(409, "현재 처리 가능한 초안이 아닙니다. 최신 카드를 확인해 주세요.");
  }
}
