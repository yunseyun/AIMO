import { GoalsPanel } from "@/components/goals/GoalsPanel";

// 목표 패널 (가이드 §4.5). 학기 정보 + GET /goals + 목표 수정(PATCH /goals/{id}).
export default function GoalsPage() {
  return <GoalsPanel />;
}
