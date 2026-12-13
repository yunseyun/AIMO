import { cn } from "@/lib/cn";

/**
 * 다람쥐 길. 채팅 머리줄의 "아이모와 대화" 오른쪽에 둔다 (가이드 §6.1의 아래 86px 길을 옮김 — 채팅·패널 세로 폭 확보).
 * 길 왼쪽 끝에 방석(house.png)이 있고, 다람쥐는 평소 방석에서 잔다(sleep). 점선 땅은 방석 오른쪽부터 깐다.
 * 머리줄 높이는 그대로 두고, 그림은 머리줄 위로 넘쳐도 된다 (클릭을 막지 않게 pointer-events 끔).
 * 포즈 원본을 0.44배로 그린다 (§6.2 모바일 배율).
 * 채팅할 때 방석에서 나와 길을 돌아다니는 동작은 다음 단계에서 붙인다.
 */
export function PetLane({ className }: { className?: string }) {
  return (
    <div className={cn("pointer-events-none relative", className)} aria-hidden="true">
      {/* 점선 땅 (lav, 10px 선 / 8px 간격, 투명도 .7). 방석과 겹치지 않게 방석 오른쪽부터 깐다 */}
      <div
        className="absolute right-0 left-[78px] bottom-1.5 h-[2px] opacity-70"
        style={{
          backgroundImage: "linear-gradient(to right, var(--color-lav) 10px, transparent 10px)",
          backgroundSize: "18px 2px",
        }}
      />
      {/* 방석 그림자 + 방석 (원본 180×134 → 66×49) */}
      <span className="absolute bottom-0.5 left-0.5 h-2.5 w-[70px] rounded-[50%] bg-lav/45 blur-[2px]" />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/aimo/pet/house.png" alt="" className="absolute bottom-1.5 left-1 w-[66px]" />
      {/* 방석 위에서 자는 다람쥐 (sleep.png 원본 144×110 → 63×48, 방석 윗면에 누운 높이) */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/aimo/pet/sleep.png"
        alt=""
        className="absolute bottom-[22px] left-[6px] w-[63px] drop-shadow-[0_3px_0_rgba(124,92,224,.12)]"
      />
    </div>
  );
}
