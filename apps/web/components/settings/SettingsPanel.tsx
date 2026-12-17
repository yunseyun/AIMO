"use client";

import { AvailabilitySection } from "@/components/settings/AvailabilitySection";
import { ChangeHistorySection } from "@/components/settings/ChangeHistorySection";
import { MemorySection } from "@/components/settings/MemorySection";
import { Section } from "@/components/settings/Section";
import { SemesterSection } from "@/components/settings/SemesterSection";
import { Switch } from "@/components/settings/Switch";
import { useUiStore } from "@/stores/ui-store";

/**
 * 설정 패널 (가이드 §4.5 "설정"): 가용 시간 · 학기 · AI가 알게 된 나 · 변경 이력 · 캐릭터.
 * 고정 일정은 조회 API가 없어 두지 않는다.
 */
export function SettingsPanel() {
  const showPet = useUiStore((s) => s.showPet);
  const setShowPet = useUiStore((s) => s.setShowPet);
  return (
    <div className="flex flex-col gap-4">
      <AvailabilitySection />
      <SemesterSection />
      <MemorySection />
      <ChangeHistorySection />
      <Section title="캐릭터">
        <div className="flex items-center justify-between gap-3">
          <p>
            다람쥐 보이기
            <span className="block text-[12.5px] text-muted">끄면 다람쥐에 붙은 도구(메모장·계산기·달력·타임어택)와 먹이주기도 숨겨져요. 이 브라우저에만 저장돼요.</span>
          </p>
          <Switch label="다람쥐 보이기" checked={showPet} onChange={setShowPet} />
        </div>
      </Section>
    </div>
  );
}
