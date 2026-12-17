/*
 * TanStack Query 키 모음. 실행 기록·조정안 승인처럼 계획이 바뀌면
 * tasks·load를 함께 무효화한다(같은 접두사로 묶어 둔다).
 * week가 "current"면 week_start를 생략해 서버가 이번 주를 정하게 한다.
 */
export const queryKeys = {
  semester: ["semester", "current"] as const,
  /** 지난 학기까지 모두 */
  semesters: ["semesters"] as const,
  goals: ["goals"] as const,
  /** 채팅 온보딩 초안 상태 (학기·목표 카드) */
  drafts: {
    all: ["drafts"] as const,
    detail: (conversationId: number, draftId: string) => ["drafts", conversationId, draftId] as const,
  },
  tasks: {
    all: ["tasks"] as const,
    week: (week: string = "current") => ["tasks", "week", week] as const,
    unassigned: ["tasks", "unassigned"] as const,
    detail: (id: number) => ["tasks", "detail", id] as const,
    progress: (id: number) => ["tasks", "progress", id] as const,
    /** 로드맵도 작업 목록이라 tasks 아래에 둔다 → 실행 기록·조정안 승인 후 tasks 무효화로 함께 갱신 */
    roadmap: (goalId: number) => ["tasks", "roadmap", goalId] as const,
  },
  rewards: ["rewards"] as const,
  reviews: {
    all: ["reviews"] as const,
    /** 0 = 이번 주, -1 = 지난주 */
    week: (offset: number) => ["reviews", offset] as const,
    semester: (id: number) => ["reviews", "semester", id] as const,
  },
  memories: ["memories"] as const,
  availabilityPattern: ["availability-pattern"] as const,
  proposals: {
    all: ["proposals"] as const,
    history: ["proposals", "history"] as const,
    detail: (id: number) => ["proposals", id] as const,
    logs: (id: number) => ["proposals", id, "logs"] as const,
  },
  load: {
    all: ["load"] as const,
    week: (week: string = "current") => ["load", week] as const,
  },
};
