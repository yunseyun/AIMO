"use client";

import { useEffect, useRef } from "react";
import { HOME, PetMotion, poseWidth } from "@/components/character/pet-motion";
import { cn } from "@/lib/cn";

interface PetLaneProps {
  className?: string;
  /** 바뀔 때마다 다람쥐가 깨어난다 (채팅 입력·메시지 수) */
  activityKey: string;
  /** AI가 답을 쓰는 중 → think 포즈 */
  thinking: boolean;
}

/**
 * 다람쥐 길. 채팅 머리줄의 "아이모와 대화" 오른쪽에 둔다 (가이드 §6.1의 아래 86px 길을 옮김 — 채팅·패널 세로 폭 확보).
 * 길 왼쪽 끝에 방석(house.png)이 있고, 다람쥐는 평소 방석에서 잔다(sleep). 점선 땅은 방석 오른쪽부터 깐다.
 * 채팅을 하면 방석에서 내려와 길을 돌아다니고, 한동안 조용하면 방석으로 돌아가 잔다 (pet-motion.ts).
 * 머리줄 높이는 그대로 두고, 그림은 머리줄 위로 넘쳐도 된다 (클릭을 막지 않게 pointer-events 끔).
 * 포즈 원본을 0.44배로 그린다 (§6.2 모바일 배율).
 */
export function PetLane({ className, activityKey, thinking }: PetLaneProps) {
  const laneRef = useRef<HTMLDivElement>(null);
  const moverRef = useRef<HTMLDivElement>(null);
  const flipRef = useRef<HTMLDivElement>(null);
  const hopRef = useRef<HTMLDivElement>(null);
  const imgRef = useRef<HTMLImageElement>(null);
  const motionRef = useRef<PetMotion | null>(null);
  const lastKeyRef = useRef(activityKey);

  useEffect(() => {
    const motion = new PetMotion({
      lane: laneRef.current!,
      mover: moverRef.current!,
      flip: flipRef.current!,
      hop: hopRef.current!,
      img: imgRef.current!,
    });
    motionRef.current = motion;
    return () => motion.dispose();
  }, []);

  useEffect(() => {
    if (lastKeyRef.current === activityKey) return;
    lastKeyRef.current = activityKey;
    motionRef.current?.wake();
  }, [activityKey]);

  useEffect(() => {
    motionRef.current?.setThinking(thinking);
  }, [thinking]);

  const sleepWidth = poseWidth("sleep");
  return (
    <div ref={laneRef} className={cn("pointer-events-none relative", className)} aria-hidden="true">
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

      {/* 다람쥐. mover = 발끝 한 점(이동), flip = 좌우 반전·포즈 폭, hop = 제자리 깡충, img = 걷기 흔들림 */}
      <div
        ref={moverRef}
        className="absolute bottom-0 left-0 size-0"
        style={{ transform: `translate(${HOME.x}px, ${-HOME.y}px)` }}
      >
        <div ref={flipRef} className="absolute bottom-0" style={{ width: sleepWidth, left: -sleepWidth / 2 }}>
          <div ref={hopRef}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              ref={imgRef}
              src="/aimo/pet/sleep.png"
              alt=""
              className="block w-full origin-bottom drop-shadow-[0_3px_0_rgba(124,92,224,.12)]"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
