/*
 * docs/api-spec.md 기준 타입. 형식이 바뀌면 api-spec과 함께 고친다.
 */

/** 캐릭터 상태 키 (docs/character-guide.md). 키는 늘어날 수 있으므로 모르는 키도 받는다. */
export type KnownMascotState =
  | "greet"
  | "goal_setting"
  | "thinking"
  | "idea"
  | "together"
  | "recorded"
  | "progress"
  | "confused"
  | "alert"
  | "adjust"
  | "support"
  | "rest"
  | "milestone"
  | "goal_done"
  | "review"
  | "comeback"
  | "reward"
  | "fed"
  | "idle"
  | "error"
  | "goodnight";
export type MascotState = KnownMascotState | (string & {});

export interface Mascot {
  state: MascotState;
}

/** POST /chat 응답의 UI 블록. ref의 ID로 서버 데이터를 다시 조회해 그린다. */
export type UiBlock =
  | { type: "goal_card"; ref: { goal_id: number } }
  | { type: "roadmap"; ref: { goal_id: number } }
  | { type: "task_card"; ref: { task_id: number } }
  | { type: "replan_card"; ref: { proposal_id: number } }
  | { type: "memory_panel"; ref: Record<string, never> }
  | { type: "review_panel"; ref: { week_start: string } }
  | { type: "calendar_view"; ref: { view: "week" | "month"; start: string } };

export type UiBlockType = UiBlock["type"];

export interface ChatRequest {
  conversation_id: number | null;
  message: string;
}

export interface ChatResponse {
  conversation_id: number;
  message_id: number;
  content: string;
  ui_blocks: UiBlock[];
  mascot?: Mascot | null;
}

/** 오류 응답 `{"detail": "..."}` */
export interface ApiErrorBody {
  detail: string;
}
