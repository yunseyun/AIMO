import { EmptyState } from "@/components/common/EmptyState";

// 회고 패널 (가이드 §4.5). 주간 회고/학기 리포트는 초안 API라 Mock으로 먼저 붙인다.
export default function ReviewPage() {
  return <EmptyState title="아직 판단할 기록이 충분하지 않아요" hint="이번 주 실행 기록이 쌓이면 함께 돌아볼 수 있어요." />;
}
