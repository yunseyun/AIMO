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
  | { type: "semester_card"; ref: SemesterCardRef }
  | { type: "goal_card"; ref: GoalCardRef }
  | { type: "roadmap"; ref: { goal_id: number } }
  | { type: "task_card"; ref: { task_id: number; progress_event_id?: number } }
  | { type: "replan_card"; ref: { proposal_id: number } }
  | { type: "memory_panel"; ref: Record<string, never> }
  | { type: "review_panel"; ref: { week_start: string } }
  | { type: "calendar_view"; ref: { view: "week" | "month"; start: string } };

export type UiBlockType = UiBlock["type"];

/* ───────── 채팅 온보딩 초안 (docs/chat-integration-handoff.md) ───────── */

export type DraftStatus = "pending" | "saved" | "superseded" | "rejected";

/**
 * 학기 확인 카드. pending은 표시할 값을 ref에 담고, 확정·취소 결과 카드는 draft_id와 결과만 담는다.
 * mode: create 새 학기 · reuse 등록된 학기 그대로 확인 · update 등록된 학기 수정
 */
export type SemesterCardRef =
  | {
      draft_id: string;
      status: "pending";
      mode: "create" | "reuse" | "update";
      semester_id: number | null;
      name: string;
      start_date: string;
      end_date: string;
    }
  | { draft_id: string; status: "saved"; semester_id: number }
  | { draft_id: string; status: "rejected" };

/** 목표 카드. goal_id만 있는 것은 저장된 목표 하나를 가리키는 기존 형식 */
export type GoalCardRef =
  | { goal_id: number; draft_id?: undefined }
  | GoalDraftCard
  | { draft_id: string; status: "saved"; goal_ids: number[] }
  | { draft_id: string; status: "rejected" };

/** 목표 초안 안의 목표 하나 (apps/api GoalCreate). 확정하면 이대로 저장된다 */
export interface GoalDraftItem {
  title: string;
  description: string | null;
  completion_criteria: string | null;
  /** null = 마감 미정 */
  deadline: string | null;
  milestones: { title: string; month_index: number; completion_criteria: string | null }[];
  /** milestone_index: 이 목표의 milestones 배열 순서 (0부터) */
  tasks: {
    title: string;
    est_minutes: number;
    done_criteria: string | null;
    milestone_index: number | null;
    week_start: string | null;
  }[];
}

/** 주차별 시간 검증 결과 (서버 계산). remaining_minutes는 기존 작업과 새 작업을 합친 값 */
export interface GoalDraftWeek extends LoadFigures {
  week_start: string;
  availability_confirmed: boolean | null;
  new_minutes: number;
}

/** 저장 전 목표 확인 카드 (apps/api agents/goal_card.py) */
export interface GoalDraftCard {
  draft_id: string;
  status: "pending";
  semester_id: number;
  goals: GoalDraftItem[];
  /** false면 서버가 확정을 거절한다. 이유는 confirmation_requirements */
  confirmable: boolean;
  confirmation_requirements: string[];
  weekly_load: GoalDraftWeek[];
  /** goals와 같은 순서. 사용자가 말한 우선순위 */
  priorities: (string | null)[];
  notes: string[];
  change_suggestions: { kind: string; description: string }[];
}

/** 학기 카드에서 고친 값. 바꾼 필드만 보낸다 (null은 422) */
export interface SemesterChanges {
  name?: string;
  start_date?: string;
  end_date?: string;
}

/** 카드 버튼이 보내는 명시적 동작. 저장은 서버에 있는 초안 원본으로 하므로 draft_id만 보낸다. */
export type ChatAction =
  | { type: "confirm_semester_draft"; draft_id: string }
  | { type: "revise_semester_draft"; draft_id: string; changes: SemesterChanges }
  | { type: "confirm_goal_draft"; draft_id: string }
  | { type: "revise_goal_draft"; draft_id: string }
  | { type: "reject_onboarding_draft"; draft_id: string };

/** GET /conversations/{id}/drafts/{draft_id} — 초안의 최신 상태 */
export interface DraftState {
  draft_id: string;
  kind: "semester" | "goal";
  status: DraftStatus;
  result: { semester_id?: number; goal_ids?: number[] } | null;
}

/* ───────── 채팅 ───────── */

export interface ChatRequest {
  conversation_id: number | null;
  /** 비어 있으면 422. action을 보낼 때도 대화 기록용 문구를 함께 보낸다 */
  message: string;
  action?: ChatAction;
}

export interface ChatResponse {
  conversation_id: number;
  message_id: number;
  content: string;
  ui_blocks: UiBlock[];
  mascot?: Mascot | null;
}

/** POST /chat/start — 채팅에 들어올 때 한 번. 재시도는 같은 request_id로 보낸다 */
export interface ChatStartRequest {
  conversation_id: number | null;
  request_id: string;
}

export interface ChatStartResponse {
  conversation_id: number;
  /** 새로 보여줄 AI 질문이 없으면 null */
  assistant_message: ChatResponse | null;
}

/** GET /conversations 항목 (최근 대화가 먼저) */
export interface Conversation {
  id: number;
  title: string | null;
  created_at: string;
  updated_at: string;
}

/** GET /conversations/{id}/messages 항목 (오래된 순) */
export interface StoredMessage {
  id: number;
  conversation_id: number;
  role: "user" | "assistant";
  content: string;
  ui_blocks: UiBlock[];
  created_at: string;
}

/* ───────── 학기 ───────── */

/** GET /semesters/current (apps/api SemesterOut). 현재 학기가 없으면 404 */
export interface Semester {
  id: number;
  name: string;
  start_date: string;
  end_date: string;
}

/* ───────── 목표 · 작업 · 실행 기록 ───────── */

export type GoalStatus = "active" | "done" | (string & {});

/** GET /goals, GET /goals/{id} */
export interface Goal {
  id: number;
  semester_id: number;
  title: string;
  description: string | null;
  completion_criteria: string | null;
  /** null = 마감 미정. 학기 종료일을 자동으로 넣지 않는다. */
  deadline: string | null;
  status: GoalStatus;
}

/** PATCH /goals/{id} — 보낸 필드만 수정. 마감·우선순위는 받지 않는다(다른 필드는 422). title은 null 불가 */
export interface GoalUpdate {
  title?: string;
  description?: string | null;
  completion_criteria?: string | null;
}

export type MilestoneStatus = "todo" | "done" | (string & {});

/** 월별 결과물 (apps/api MilestoneOut) */
export interface Milestone {
  id: number;
  goal_id: number;
  title: string;
  /** 목표 안에서 첫 달 = 1. 날짜가 아니라 상대 순서다 */
  month_index: number;
  completion_criteria: string | null;
  status: MilestoneStatus;
}

/** GET /goals/{id}/roadmap (apps/api RoadmapOut) */
export interface Roadmap {
  goal: Goal;
  milestones: (Milestone & { tasks: Task[] })[];
  /** milestone_id가 null인 작업. 마일스톤에 연결되고 주만 미배정인 작업은 그 마일스톤의 tasks에 있다 */
  unassigned_tasks: Task[];
}

export type TaskStatus = "todo" | "partial" | "done" | "postponed" | "skipped";

/** GET /tasks, GET /tasks/{id} */
export interface Task {
  id: number;
  goal_id: number;
  /** null = 마일스톤 미연결 */
  milestone_id: number | null;
  title: string;
  est_minutes: number;
  done_criteria: string;
  /** 해당 주의 월요일. null = 주 미배정 */
  week_start: string | null;
  status: TaskStatus;
  progress_percent: number;
}

/** POST /tasks/{id}/progress 요청 */
export interface ProgressRequest {
  status: Exclude<TaskStatus, "todo">;
  /** 지금까지의 전체 진행률. partial은 1~99 필수, done은 생략 시 100 */
  percent?: number;
  note?: string;
  /** 사용자가 말한 사유만 담는다 */
  reason?: string;
  actual_minutes?: number | null;
  /** 실제로 작업한 한국 날짜. 생략하면 오늘 */
  performed_on?: string;
}

/** POST /tasks/{id}/progress 응답 (201) */
export interface ProgressResponse {
  task: Task;
  event_id: number;
}

/** GET /tasks/{id}/progress 항목 (초안). 실행 취소·정정도 corrects_event_id가 있는 새 이벤트로 쌓인다. */
export interface ProgressEvent {
  id: number;
  task_id: number;
  status: TaskStatus;
  percent: number;
  /** 없으면 null (Mock은 빈 문자열) */
  note: string | null;
  reason: string | null;
  actual_minutes: number | null;
  performed_on: string;
  recorded_at: string;
  corrects_event_id: number | null;
}

export interface TaskQuery {
  week_start?: string;
  status?: TaskStatus;
  unassigned?: boolean;
}

/* ───────── 부하 ───────── */

export type LoadStatus = "within" | "using_buffer" | "needs_adjustment";
export type AvailabilitySource = "user" | "chat" | "last_week" | "pattern";

/**
 * 부하 수치 (apps/api LoadFigures). 조정안의 impact에도 같은 형식이 쓰인다.
 * 가용 시간을 알 수 없으면(첫 사용) remaining_minutes 외의 값이 null이다 (프론트는 "검증 불가"로 표시).
 */
export interface LoadFigures {
  available_minutes: number | null;
  usable_minutes: number | null;
  remaining_minutes: number;
  overload_minutes: number | null;
  over_available_minutes: number | null;
  load_status: LoadStatus | null;
  feasible: boolean | null;
}

/** GET /load */
export interface Load extends LoadFigures {
  availability_source: AvailabilitySource | null;
  availability_confirmed: boolean | null;
}

/** PUT /availability 요청. 그 주에 쓸 수 있는 전체 시간을 직접 입력한 값으로 저장한다 */
export interface AvailabilityRequest {
  /** 월요일. 생략하면 이번 주 */
  week_start?: string;
  available_minutes: number;
  source: "user" | "chat";
}

export interface Availability {
  week_start: string;
  available_minutes: number | null;
  source: AvailabilitySource | null;
  confirmed: boolean | null;
}

/** GET·PUT /availability-pattern. 하루 기준 분 */
export interface AvailabilityPattern {
  weekday_minutes: number;
  weekend_minutes: number;
}

/* ───────── 재계획 조정안 ───────── */

export type ProposalStatus = "pending" | "approved" | "rejected" | "reverted";

/** 조정안 액션 (open-decisions #7 확정: postpone · set_minutes · assign_week) */
export type ProposalChange =
  | { task_id: number; action: "postpone" }
  | { task_id: number; action: "set_minutes"; new_est_minutes: number }
  | { task_id: number; action: "assign_week"; week_start: string };

/** POST /proposals 요청 (B2가 만든다) */
export interface ProposalCreate {
  /** 영향을 계산할 주. 생략하면 이번 주 */
  week_start?: string;
  reason: string;
  changes: ProposalChange[];
}

/** GET /proposals/{id} — 조정안 카드(replan_card) 데이터 */
export interface Proposal {
  id: number;
  status: ProposalStatus;
  week_start: string;
  base_plan_version: number;
  reason: string;
  changes: ProposalChange[];
  /** 서버가 계산한 예상 영향. 화면에서 다시 계산하지 않는다 (가이드 §8) */
  impact: { current: LoadFigures; after_proposal: LoadFigures };
}

/** POST /proposals/{id}/approve · reject · revert 응답 */
export interface ProposalDecision {
  id: number;
  status: ProposalStatus;
}

/** GET /proposals/{id}/logs 항목. kind: 승인 반영(apply) / 되돌리기(revert) */
export interface ChangeLog {
  id: number;
  proposal_id: number;
  kind: "apply" | "revert";
  task_id: number | null;
  field: string;
  before: unknown;
  after: unknown;
  created_at: string;
}

/** GET /proposals 항목 (전체 변경 이력). 최신 조정안이 먼저 온다 */
export interface ProposalHistoryItem {
  id: number;
  status: ProposalStatus;
  week_start: string;
  reason: string;
  changes: ProposalChange[];
  created_at: string;
  /** 승인·거절한 시각. pending이면 null. 되돌린 시각은 revert 이력의 created_at */
  decided_at: string | null;
  /** 승인·되돌리기 이력, 오래된 순. 승인하지 않았으면 빈 배열 */
  logs: ChangeLog[];
  /** changes·logs가 가리키는 작업 제목 (보관한 작업 포함) */
  tasks: { id: number; title: string }[];
  /** 지금 되돌릴 수 있는지. 승인 뒤 계획이 바뀌었거나 작업을 보관했으면 false */
  can_revert: boolean;
}

/* ───────── 주간 회고 ───────── */

/** 작업별 가장 최근 기록의 상태로 센 수치 (apps/api ReviewMetrics) */
export interface ReviewMetrics {
  completed_task_count: number;
  partial_task_count: number;
  postponed_task_count: number;
  skipped_task_count: number;
  /** 완료한 작업의 예상 분 합계 */
  completed_est_minutes: number;
}

/** GET /reviews/semester. 저장하지 않고 조회할 때마다 계산한다 */
export interface SemesterReview {
  semester: Semester;
  /** 집계 마지막 날 = min(오늘, 학기 종료일). 학기 시작 전이면 null */
  counted_until: string | null;
  metrics: ReviewMetrics;
  /** 보관하지 않은 항목 수와 그중 달성 확인한 수 */
  goals: { total: number; completed: number };
  milestones: { total: number; completed: number };
  /** 학기 첫 주부터 counted_until이 속한 주까지. 기록 없는 주도 0으로 들어 있다 */
  weekly: { week_start: string; metrics: ReviewMetrics }[];
  references: { task_id: number; event_id: number }[];
}

/** GET·POST /reviews/weekly. 수치는 회고를 만든 시점으로 고정된다 */
export interface WeeklyReview {
  id: number;
  period: { week_start: string; week_end: string };
  metrics: ReviewMetrics;
  /** AI가 기록을 근거로 쓴 문장. 아직 쓰지 않았으면 null */
  narrative: string | null;
  /** 집계한 작업과 그 기준이 된 실행 기록 */
  references: { task_id: number; event_id: number }[];
}

/* ───────── 기억 ───────── */

/** GET /memories. stated 내가 말한 것 · inferred 기록에서 추론한 것 */
export interface Memory {
  id: number;
  kind: "stated" | "inferred";
  content: string;
  /** 적용 범위. null = 전체 */
  scope: string | null;
  source: string;
  evidence: Record<string, unknown>[];
  /** 근거 기록 수 */
  sample_size: number | null;
  /** off면 추천에 쓰지 않는다 */
  status: "active" | "off";
  /** 추론한 기억은 사용자가 확인해야 추천에 쓴다 */
  last_confirmed_at: string | null;
}

/** PATCH /memories/{id} — 보낸 필드만 수정 */
export interface MemoryUpdate {
  content?: string;
  scope?: string | null;
  status?: Memory["status"];
}

/* ───────── 보상(도토리) ───────── */

export type RewardType = "task" | "milestone" | "goal" | "weekly_review";

/**
 * 도토리 지급·회수 거래 (data-model RewardTransaction).
 * 회수는 acorn_delta가 음수다. 작업 보상은 예상 분을 누적해 30분마다 1개라 한 번 완료해도 0개일 수 있다.
 */
export interface RewardTransaction {
  id: number;
  reward_type: RewardType;
  target_id: number;
  /** 지급·회수를 일으킨 실행 기록 이벤트. 작업 외 보상은 null. 이 필드가 없는 서버 버전도 null로 본다 */
  cause_event_id: number | null;
  minutes_delta: number;
  acorn_delta: number;
  created_at: string;
}

/** GET /rewards 서버 응답 (apps/api RewardsOut). history는 최신 거래가 먼저 온다. */
export interface RewardsOut {
  /** 도토리 잔액 */
  acorns: number;
  /** 보상 자격이 있는 완료 작업의 예상 분 누적 */
  task_minutes: number;
  /** 다음 도토리로 넘어가지 못한 분 (task_minutes % 30) */
  carry_minutes: number;
  history: (Omit<RewardTransaction, "cause_event_id"> & { cause_event_id?: number | null })[];
}

/** POST /rewards/feed 응답 (초안 — 프론트 제안, B1 합의 필요) */
export interface FeedResult {
  /** 먹이를 준 뒤 남은 도토리 */
  acorns: number;
}

/** 화면에서 쓰는 도토리 정보. getRewards()가 RewardsOut을 이 형태로 바꿔 준다. */
export interface Rewards {
  balance: number;
  /** 다음 작업 도토리까지 남은 예상 분. 지급 기준(30분)은 서버 설정값이라 화면에서 계산하지 않는다. */
  minutes_to_next_acorn: number;
  history: RewardTransaction[];
}

/** 오류 응답 `{"detail": "..."}` */
export interface ApiErrorBody {
  detail: string;
}
