import { EmptyState } from "@/components/common/EmptyState";

// 로드맵 패널 (가이드 §4.5). GET /goals/{id}/roadmap 연동은 이후 단계에서 붙인다.
export default function RoadmapPage() {
  return <EmptyState title="아직 로드맵이 없어요" hint="목표를 정하면 월별 단계와 이번 주 작업이 여기에 나타나요." />;
}
