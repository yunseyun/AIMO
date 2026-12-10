import { EmptyState } from "@/components/common/EmptyState";

// 목표 패널 (가이드 §4.5). GET /goals 연동은 이후 단계에서 붙인다.
export default function GoalsPage() {
  return <EmptyState title="아직 정한 목표가 없어요" hint="채팅에서 이번 학기 목표를 말해 주면 함께 정리해요." />;
}
