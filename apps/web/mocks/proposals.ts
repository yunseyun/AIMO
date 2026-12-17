import { ApiError } from "@/lib/api/client";
import { thisWeekStart } from "@/lib/week";
import { mockDb, mockSleep, type MockProposal } from "@/mocks/db";
import { assertMonday, computeLoadFigures, findTask } from "@/mocks/tasks";
import type { ChangeLog, Proposal, ProposalChange, ProposalCreate, ProposalDecision, ProposalHistoryItem, Task } from "@/types/api";

/*
 * 재계획 조정안 Mock. 규칙은 docs/api-spec.md "POST /proposals" ~ "재계획 되돌리기(초안)"를 따른다.
 * - 만들 때(pending)는 작업을 바꾸지 않고 영향(impact)만 계산한다.
 * - 승인: base_plan_version이 현재 계획 버전과 다르면 409. 반영하면 변경 이력(kind: apply)을 남긴다.
 * - 되돌리기: 승인 직후 버전(approved_plan_version)에서 계획이 바뀌었으면 409.
 */

const clone = <T>(v: T): T => structuredClone(v);
type Field = "status" | "week_start" | "est_minutes";

function findProposal(id: number) {
  const p = mockDb().proposals.find((x) => x.id === id);
  if (!p) throw new ApiError(404, "조정안을 찾을 수 없어요.");
  return p;
}

/** 응답에는 조정안 조회에 없는 값(서버 내부 버전·시각)을 넣지 않는다 */
function toProposal(p: MockProposal): Proposal {
  const out: Partial<MockProposal> = clone(p);
  delete out.approved_plan_version;
  delete out.created_at;
  delete out.decided_at;
  return out as Proposal;
}

/** 작업 하나에 액션을 적용하고, 바뀐 필드의 이전·이후 값을 돌려준다 */
function applyChange(task: Task, change: ProposalChange): { field: Field; before: unknown; after: unknown }[] {
  const before = { status: task.status, week_start: task.week_start, est_minutes: task.est_minutes };
  switch (change.action) {
    case "postpone":
      task.status = "postponed";
      task.week_start = null;
      break;
    case "set_minutes":
      task.est_minutes = change.new_est_minutes;
      break;
    case "assign_week":
      task.week_start = change.week_start;
      // 미룬 작업을 다시 배정하면 진행률 0%는 todo, 1~99%는 partial
      if (task.status === "postponed") task.status = task.progress_percent > 0 ? "partial" : "todo";
      break;
  }
  return (["status", "week_start", "est_minutes"] as const)
    .filter((f) => before[f] !== task[f])
    .map((f) => ({ field: f, before: before[f], after: task[f] }));
}

function validateChange(change: ProposalChange) {
  findTask(change.task_id);
  if (change.action === "set_minutes" && !(Number.isInteger(change.new_est_minutes) && change.new_est_minutes >= 0)) {
    throw new ApiError(422, "set_minutes에는 new_est_minutes가 필요합니다.");
  }
  if (change.action === "assign_week") assertMonday(change.week_start);
}

/** POST /proposals (B2가 호출. 지연 없음 — Mock /chat이 직접 쓴다) */
export function createProposal(req: ProposalCreate): Proposal {
  const db = mockDb();
  const week = req.week_start ?? thisWeekStart();
  assertMonday(week);
  if (!req.reason.trim() || req.changes.length === 0) throw new ApiError(422, "reason과 changes가 필요합니다.");
  req.changes.forEach(validateChange);

  const simulated = clone(db.tasks);
  for (const c of req.changes) applyChange(simulated.find((t) => t.id === c.task_id)!, c);

  const proposal: MockProposal = {
    id: db.proposals.length ? Math.max(...db.proposals.map((p) => p.id)) + 1 : 12,
    status: "pending",
    week_start: week,
    base_plan_version: db.planVersion,
    approved_plan_version: null,
    created_at: new Date().toISOString(),
    decided_at: null,
    reason: req.reason,
    changes: clone(req.changes),
    impact: { current: computeLoadFigures(week), after_proposal: computeLoadFigures(week, simulated) },
  };
  db.proposals.push(proposal);
  return toProposal(proposal);
}

/** GET /proposals — 전체 변경 이력, 최신순 */
export async function mockGetProposalHistory(): Promise<ProposalHistoryItem[]> {
  await mockSleep(200, 400);
  const db = mockDb();
  return clone(
    db.proposals
      .toSorted((a, b) => b.id - a.id)
      .slice(0, 50)
      .map(({ id, status, week_start, reason, changes, created_at, decided_at, approved_plan_version }) => ({
        id,
        status,
        week_start,
        reason,
        changes,
        created_at,
        decided_at,
        logs: db.changeLogs.filter((l) => l.proposal_id === id),
        tasks: [...new Set(changes.map((c) => c.task_id))].map((taskId) => ({ id: taskId, title: findTask(taskId).title })),
        can_revert: status === "approved" && approved_plan_version === db.planVersion,
      })),
  );
}

/** GET /proposals/{id} */
export async function mockGetProposal(id: number): Promise<Proposal> {
  await mockSleep(200, 400);
  return toProposal(findProposal(id));
}

/** POST /proposals/{id}/approve */
export async function mockApproveProposal(id: number): Promise<ProposalDecision> {
  await mockSleep(400, 700);
  const db = mockDb();
  const p = findProposal(id);
  if (p.status === "approved") return { id, status: "approved" };
  if (p.status !== "pending") throw new ApiError(409, "이미 처리한 조정안입니다.");
  if (p.base_plan_version !== db.planVersion) throw new ApiError(409, "계획이 바뀌어 새 조정안이 필요해요.");

  const now = new Date().toISOString();
  for (const c of p.changes) {
    for (const diff of applyChange(findTask(c.task_id), c)) {
      db.changeLogs.push({ id: db.changeLogs.length + 1, proposal_id: id, kind: "apply", task_id: c.task_id, ...diff, created_at: now });
    }
  }
  db.planVersion++;
  p.approved_plan_version = db.planVersion;
  p.status = "approved";
  p.decided_at = now;
  return { id, status: "approved" };
}

/** POST /proposals/{id}/reject */
export async function mockRejectProposal(id: number): Promise<ProposalDecision> {
  await mockSleep(300, 500);
  const p = findProposal(id);
  if (p.status === "rejected") return { id, status: "rejected" };
  if (p.status !== "pending") throw new ApiError(409, "이미 처리한 조정안입니다.");
  p.status = "rejected";
  p.decided_at = new Date().toISOString();
  return { id, status: "rejected" };
}

/** GET /proposals/{id}/logs */
export async function mockGetProposalLogs(id: number): Promise<ChangeLog[]> {
  await mockSleep(150, 300);
  findProposal(id);
  return clone(mockDb().changeLogs.filter((l) => l.proposal_id === id));
}

/** POST /proposals/{id}/revert (초안) */
export async function mockRevertProposal(id: number): Promise<ProposalDecision> {
  await mockSleep(400, 700);
  const db = mockDb();
  const p = findProposal(id);
  if (p.status === "reverted") return { id, status: "reverted" };
  if (p.status !== "approved") throw new ApiError(409, "승인된 조정안만 되돌릴 수 있어요.");
  if (p.approved_plan_version !== db.planVersion) {
    throw new ApiError(409, "승인 이후 계획이 바뀌어 되돌릴 수 없어요. 최신 계획을 확인해 주세요.");
  }

  const now = new Date().toISOString();
  const applied = db.changeLogs.filter((l) => l.proposal_id === id && l.kind === "apply");
  for (const log of [...applied].reverse()) {
    Object.assign(findTask(log.task_id!), { [log.field]: log.before });
    db.changeLogs.push({ ...log, id: db.changeLogs.length + 1, kind: "revert", before: log.after, after: log.before, created_at: now });
  }
  db.planVersion++;
  p.status = "reverted";
  return { id, status: "reverted" };
}
