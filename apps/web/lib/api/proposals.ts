import { USE_MOCK } from "@/lib/config";
import { apiFetch } from "@/lib/api/client";
import {
  mockApproveProposal,
  mockGetProposal,
  mockGetProposalLogs,
  mockRejectProposal,
  mockRevertProposal,
} from "@/mocks/proposals";
import type { ChangeLog, Proposal, ProposalDecision } from "@/types/api";

/*
 * 재계획 조정안 (api-spec "POST /proposals" ~ "재계획 되돌리기").
 * 조정안은 B2가 POST /proposals로 만든다. 프론트는 조회·승인·거절·되돌리기만 한다.
 */

/** GET /proposals/{id} */
export function getProposal(id: number): Promise<Proposal> {
  if (USE_MOCK) return mockGetProposal(id);
  return apiFetch<Proposal>(`/proposals/${id}`);
}

/**
 * POST /proposals/{id}/approve.
 * 409: 계획이 바뀌어 새 조정안이 필요하거나(base_plan_version 불일치) 이미 거절한 조정안.
 */
export function approveProposal(id: number): Promise<ProposalDecision> {
  if (USE_MOCK) return mockApproveProposal(id);
  return apiFetch<ProposalDecision>(`/proposals/${id}/approve`, { method: "POST", body: "{}" });
}

/** POST /proposals/{id}/reject. 409: 이미 승인한 조정안 */
export function rejectProposal(id: number): Promise<ProposalDecision> {
  if (USE_MOCK) return mockRejectProposal(id);
  return apiFetch<ProposalDecision>(`/proposals/${id}/reject`, { method: "POST", body: "{}" });
}

/** GET /proposals/{id}/logs — 변경 이력 */
export function getProposalLogs(id: number): Promise<ChangeLog[]> {
  if (USE_MOCK) return mockGetProposalLogs(id);
  return apiFetch<ChangeLog[]>(`/proposals/${id}/logs`);
}

/**
 * POST /proposals/{id}/revert — [재계획 되돌리기] (초안).
 * 409: 승인 이후 계획이 바뀌었거나 승인된 조정안이 아님.
 */
export function revertProposal(id: number): Promise<ProposalDecision> {
  if (USE_MOCK) return mockRevertProposal(id);
  return apiFetch<ProposalDecision>(`/proposals/${id}/revert`, { method: "POST", body: "{}" });
}
