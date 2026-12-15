import { ApiError } from "@/lib/api/client";
import { todaySeoul } from "@/lib/week";
import { mockDb } from "@/mocks/db";
import type { ChatAction, ChatResponse, DraftState, Semester, SemesterChanges, UiBlock } from "@/types/api";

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

const drafts = new Map<string, SemesterDraft>();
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
  const db = mockDb();
  switch (action.type) {
    case "confirm_semester_draft": {
      const id = draft.semesterId ?? 3;
      db.semester = { id, ...draft.values };
      Object.assign(draft, { status: "saved", result: { semester_id: id } });
      collected = {};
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
