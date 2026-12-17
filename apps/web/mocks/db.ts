import { addDays, thisWeekStart } from "@/lib/week";
import type { ChangeLog, Goal, LoadFigures, Milestone, Proposal, RewardTransaction, Semester, Task } from "@/types/api";

/*
 * 화면 개발용 Mock 저장소. 새로고침하면 처음 상태로 돌아간다.
 * 값은 docs/api-spec.md 예시를 따른다(작업 1~4, 가용 480분, 여유 20%).
 * 목표 2와 작업 5·6은 레일의 "목표별 묶음"과 "미룬·건너뛴 작업" 확인용으로 추가했다.
 * 주 배정은 접속한 날의 이번 주 월요일로 맞춘다.
 */

export interface MockProgressEvent {
  id: number;
  task_id: number;
  status: Task["status"];
  percent: number;
  note: string;
  reason: string;
  actual_minutes: number | null;
  performed_on: string;
  recorded_at: string;
  corrects_event_id: number | null;
  /** 이 기록 직전의 작업 값. [실행 취소] Mock에서 되돌릴 때 쓴다. */
  before: Pick<Task, "status" | "progress_percent" | "week_start">;
}

export interface MockProposal extends Proposal {
  approved_plan_version: number | null;
  created_at: string;
  decided_at: string | null;
}

interface MockDb {
  weekStart: string;
  /** 현재 학기. null이면 GET /semesters/current가 404 */
  semester: Semester | null;
  goals: Goal[];
  milestones: Milestone[];
  tasks: Task[];
  /** 주별 가용 시간. 없으면 GET /load가 "검증 불가"(null)를 돌려준다. */
  availability: Record<string, { minutes: number; source: "user" | "chat" | "last_week" | "pattern"; confirmed: boolean }>;
  /** [실행 취소]용: 주별 마지막 변경 직전 값 */
  availabilityUndo: Record<string, { before: MockDb["availability"][string] | undefined }>;
  events: MockProgressEvent[];
  nextEventId: number;
  /** 실패 확인용: 여기 있는 작업은 다음 실행 기록 한 번이 네트워크 오류로 실패한다. */
  failOnce: Set<number>;
  /**
   * 사용자 계획 버전 (User.plan_version). 작업 배정·예상 시간·진행률·가용 시간이 바뀔 때마다 올린다.
   * 조정안 승인·되돌리기의 409 판정에 쓴다.
   */
  planVersion: number;
  proposals: MockProposal[];
  changeLogs: ChangeLog[];
  /** 도토리 원장 (GET /rewards 초안). 지난주까지 모은 값으로 시작한다. */
  rewards: { balance: number; taskMinutesTotal: number; history: RewardTransaction[]; nextTxId: number };
}

/** 서버 설정값 하나로 관리하는 여유 비율 (api-spec: MVP 20%). 하드코딩은 Mock에서만. */
export const MOCK_BUFFER_RATIO = 0.2;

/** 작업 도토리 기준: 완료한 작업의 예상 분 누적 30분마다 1개 (open-decisions #5). 하드코딩은 Mock에서만. */
export const MOCK_ACORN_MINUTES = 30;

let db: MockDb | null = null;

function seed(): MockDb {
  const week = thisWeekStart();
  const goals: Goal[] = [
    {
      id: 1,
      semester_id: 2,
      title: "포트폴리오 프로젝트 완성",
      description: "학기 안에 시연 가능한 프로젝트를 완성한다.",
      completion_criteria: "작동하는 데모와 프로젝트 소개 자료 완성",
      deadline: null,
      status: "active",
    },
    {
      id: 2,
      semester_id: 2,
      title: "토익 800점",
      description: "학기 말 정기 시험에서 800점을 넘긴다.",
      completion_criteria: "공식 성적표 800점 이상",
      deadline: null,
      status: "active",
    },
  ];
  // 목표 1: 기획(진행 중) → 데모 → 발표 준비. 목표 2: 첫 단계 완료, 작업은 마일스톤 미연결(로드맵의 "단계 밖 작업" 확인용)
  const milestones: Milestone[] = [
    { id: 10, goal_id: 1, title: "프로젝트 기획 확정", month_index: 1, completion_criteria: "주제와 핵심 기능 목록 확정", status: "todo" },
    { id: 11, goal_id: 1, title: "데모 완성", month_index: 2, completion_criteria: "핵심 기능을 직접 시연할 수 있음", status: "todo" },
    { id: 12, goal_id: 1, title: "소개 자료와 발표 준비", month_index: 3, completion_criteria: "5분 발표 자료와 시연 영상 완성", status: "todo" },
    { id: 20, goal_id: 2, title: "현재 실력 확인", month_index: 1, completion_criteria: "진단 모의고사 1회 응시", status: "done" },
    { id: 21, goal_id: 2, title: "LC·RC 약점 보완", month_index: 2, completion_criteria: "파트별 오답 노트 정리", status: "todo" },
  ];
  const tasks: Task[] = [
    { id: 1, goal_id: 1, milestone_id: 10, title: "주제 후보 3개 정리", est_minutes: 60, done_criteria: "후보 3개와 장단점 메모 작성", week_start: week, status: "todo", progress_percent: 0 },
    { id: 2, goal_id: 1, milestone_id: 10, title: "유사 서비스 조사", est_minutes: 90, done_criteria: "비교표 작성", week_start: week, status: "partial", progress_percent: 50 },
    { id: 3, goal_id: 1, milestone_id: 10, title: "핵심 기능 목록 작성", est_minutes: 120, done_criteria: "핵심 기능 5개와 우선순위 정리", week_start: week, status: "todo", progress_percent: 0 },
    { id: 4, goal_id: 2, milestone_id: null, title: "LC 모의고사 1회", est_minutes: 90, done_criteria: "1회분 풀고 오답 표시", week_start: week, status: "todo", progress_percent: 0 },
    { id: 5, goal_id: 2, milestone_id: null, title: "RC 단어 복습", est_minutes: 30, done_criteria: "단어장 1일치 복습", week_start: week, status: "skipped", progress_percent: 0 },
    { id: 6, goal_id: 1, milestone_id: 10, title: "인터뷰 질문 만들기", est_minutes: 45, done_criteria: "질문 8개 작성", week_start: null, status: "postponed", progress_percent: 0 },
  ];
  const db: MockDb = {
    weekStart: week,
    // 접속한 주가 15주 차인 16주짜리 학기 (목표의 semester_id 2와 같은 학기)
    semester: { id: 2, name: "2026년 2학기", start_date: addDays(week, -14 * 7), end_date: addDays(week, 2 * 7 - 1) },
    goals,
    milestones,
    tasks,
    availability: { [week]: { minutes: 480, source: "user", confirmed: true } },
    availabilityUndo: {},
    events: [],
    nextEventId: 1,
    failOnce: new Set(),
    planVersion: 7,
    ...seedHistory(week),
    // 지난주: 작업 285분(도토리 9개, 다음 도토리까지 15분) + 주간 회고 3개 = 12개
    rewards: {
      balance: 12,
      taskMinutesTotal: 285,
      history: [
        { id: 2, reward_type: "weekly_review", target_id: 1, cause_event_id: null, minutes_delta: 0, acorn_delta: 3, created_at: "2026-11-29T12:00:00Z" },
        { id: 1, reward_type: "task", target_id: 90, cause_event_id: null, minutes_delta: 285, acorn_delta: 9, created_at: "2026-11-28T09:00:00Z" },
      ],
      nextTxId: 3,
    },
  };
  applyScenario(db, readScenario());
  // 작업이 없는 시나리오에는 이력도 없다
  if (db.tasks.length === 0) Object.assign(db, { proposals: [], changeLogs: [] });
  return db;
}

/** 지난주까지의 조정 이력: 그대로 둠 → 되돌림 → 반영함. 마지막 것은 지금 작업 값과 맞아 되돌릴 수 있다 */
function seedHistory(week: string): Pick<MockDb, "proposals" | "changeLogs"> {
  const lastWeek = addDays(week, -7);
  const at = (day: number, time: string) => `${addDays(week, day)}T${time}:00Z`;
  const figures: LoadFigures = {
    available_minutes: 480,
    usable_minutes: 384,
    remaining_minutes: 360,
    overload_minutes: 0,
    over_available_minutes: 0,
    load_status: "within",
    feasible: true,
  };
  const common = { week_start: lastWeek, impact: { current: figures, after_proposal: figures } };
  const change = (id: number, proposal_id: number, kind: ChangeLog["kind"], task_id: number, created_at: string, field: string, before: unknown, after: unknown): ChangeLog =>
    ({ id, proposal_id, kind, task_id, field, before, after, created_at });
  return {
    proposals: [
      {
        ...common,
        id: 9,
        status: "rejected",
        base_plan_version: 3,
        approved_plan_version: null,
        reason: "지난주 시간이 부족해 LC 모의고사를 이번 주로 옮겨요.",
        changes: [{ task_id: 4, action: "assign_week", week_start: week }],
        created_at: at(-7, "03:10"),
        decided_at: at(-7, "03:12"),
      },
      {
        ...common,
        id: 10,
        status: "reverted",
        base_plan_version: 4,
        approved_plan_version: 5,
        reason: "기능 목록을 핵심만 먼저 정리해요.",
        changes: [{ task_id: 3, action: "set_minutes", new_est_minutes: 60 }],
        created_at: at(-6, "11:00"),
        decided_at: at(-6, "11:02"),
      },
      {
        ...common,
        id: 11,
        status: "approved",
        base_plan_version: 6,
        approved_plan_version: 7,
        reason: "아르바이트가 늘어서 인터뷰 질문은 미루고 조사 시간을 줄여요.",
        changes: [
          { task_id: 6, action: "postpone" },
          { task_id: 2, action: "set_minutes", new_est_minutes: 90 },
        ],
        created_at: at(-3, "12:20"),
        decided_at: at(-3, "12:24"),
      },
    ],
    changeLogs: [
      change(1, 10, "apply", 3, at(-6, "11:02"), "est_minutes", 120, 60),
      change(2, 10, "revert", 3, at(-6, "11:30"), "est_minutes", 60, 120),
      change(3, 11, "apply", 6, at(-3, "12:24"), "status", "todo", "postponed"),
      change(4, 11, "apply", 6, at(-3, "12:24"), "week_start", lastWeek, null),
      change(5, 11, "apply", 2, at(-3, "12:24"), "est_minutes", 120, 90),
    ],
  };
}

/*
 * 화면 상태 확인용 시나리오. 주소 끝에 ?mock=이름 을 붙이면 처음 상태를 바꾼다. 예: /chat?mock=over
 * 남은 작업은 기본 315분(쓸 수 있는 시간 384분)이다.
 */
export const MOCK_SCENARIOS = {
  over: "가용 4시간 → 조정 필요(needs_adjustment)",
  buffer: "가용 6시간 → 여유 시간 사용(using_buffer)",
  unknown: "가용 시간 모름 → 검증 불가",
  suggested: "지난주 값으로 만든 제안값 → 확인 전",
  progress: "작업 1 완료, 작업 3 30% 진행",
  empty: "이번 주 작업 없음",
  nogoals: "목표 없음 (첫 사용)",
  fail: "작업마다 첫 체크는 네트워크 오류로 실패",
  nosemester: "첫 사용(학기·목표·가용 시간 없음) → AI가 먼저 학기를 묻는다",
  upcoming: "다음 학기만 있음(개강 전)",
  history: "지난 대화가 있는 상태 (mocks/chat.ts)",
} as const;
type Scenario = keyof typeof MOCK_SCENARIOS;

function readScenario(): Scenario | null {
  if (typeof window === "undefined") return null;
  const name = new URLSearchParams(window.location.search).get("mock");
  return name && name in MOCK_SCENARIOS ? (name as Scenario) : null;
}

function applyScenario(db: MockDb, scenario: Scenario | null) {
  const week = db.weekStart;
  const set = (id: number, patch: Partial<Task>) => Object.assign(db.tasks.find((t) => t.id === id)!, patch);
  switch (scenario) {
    case "over":
      db.availability[week] = { minutes: 240, source: "chat", confirmed: true };
      break;
    case "buffer":
      db.availability[week] = { minutes: 360, source: "user", confirmed: true };
      break;
    case "unknown":
      delete db.availability[week];
      break;
    case "suggested":
      db.availability[week] = { minutes: 540, source: "last_week", confirmed: false };
      break;
    case "progress":
      set(1, { status: "done", progress_percent: 100 });
      set(3, { status: "partial", progress_percent: 30 });
      break;
    case "empty":
      db.tasks = [];
      break;
    case "nogoals":
      db.goals = [];
      db.milestones = [];
      db.tasks = [];
      break;
    case "fail":
      db.failOnce = new Set(db.tasks.map((t) => t.id));
      break;
    case "nosemester":
      db.semester = null;
      db.goals = [];
      db.milestones = [];
      db.tasks = [];
      db.availability = {};
      break;
    case "upcoming":
      db.semester = { id: 3, name: "2027년 1학기", start_date: addDays(week, 16), end_date: addDays(week, 16 + 15 * 7) };
      break;
  }
}

/** Mock 저장소. 처음 쓸 때 만든다(모듈을 불러오는 시점에 현재 날짜를 읽지 않도록). */
export function mockDb(): MockDb {
  db ??= seed();
  return db;
}

export const mockSleep = (min: number, max: number) =>
  new Promise((r) => setTimeout(r, min + Math.random() * (max - min)));
