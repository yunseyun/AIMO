"use client";

import { useEffect, useRef, type PointerEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { HOME, PetMotion, poseWidth } from "@/components/character/pet-motion";
import { onPetReact, petReact } from "@/components/character/pet-reactions";
import { getRewards } from "@/lib/api/tasks";
import { cn } from "@/lib/cn";
import { queryKeys } from "@/lib/query-keys";

/** 이만큼 움직이면 누르기가 아니라 끌기로 본다 (가이드 §6.4) */
const DRAG_START_PX = 5;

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
 * 누르면 반응하고(쓰다듬기), 끌면 들려 올라왔다가 놓은 곳의 길이나 방석에 내려앉는다.
 * 머리줄 높이는 그대로 두고, 그림은 머리줄 위로 넘쳐도 된다 (다람쥐 말고는 클릭을 막지 않게 pointer-events 끔).
 * 포즈 원본을 0.44배로 그린다 (§6.2 모바일 배율).
 */
export function PetLane({ className, activityKey, thinking }: PetLaneProps) {
  const laneRef = useRef<HTMLDivElement>(null);
  const moverRef = useRef<HTMLDivElement>(null);
  const flipRef = useRef<HTMLButtonElement>(null);
  const hopRef = useRef<HTMLDivElement>(null);
  const imgRef = useRef<HTMLImageElement>(null);
  const bubbleRef = useRef<HTMLSpanElement>(null);
  const motionRef = useRef<PetMotion | null>(null);
  /** 누른 지점과, 잡은 곳에서 발끝까지의 거리 */
  const grabRef = useRef<{ x: number; y: number; dx: number; dy: number; moved: boolean } | null>(null);
  /** 끌고 난 뒤 따라오는 click은 쓰다듬기로 치지 않는다 */
  const skipClickRef = useRef(false);
  const lastKeyRef = useRef(activityKey);

  useEffect(() => {
    const motion = new PetMotion({
      lane: laneRef.current!,
      mover: moverRef.current!,
      flip: flipRef.current!,
      hop: hopRef.current!,
      img: imgRef.current!,
      bubble: bubbleRef.current!,
    });
    motionRef.current = motion;
    const off = onPetReact((reaction) => motion.react(reaction));
    return () => {
      off();
      motion.dispose();
    };
  }, []);

  // 도토리가 실제로 늘었을 때만 기뻐한다 (처음 불러올 때·회수될 때는 그대로)
  const balance = useQuery({ queryKey: queryKeys.rewards, queryFn: getRewards }).data?.balance;
  const lastBalanceRef = useRef(balance);
  useEffect(() => {
    const before = lastBalanceRef.current;
    lastBalanceRef.current = balance;
    if (before !== undefined && balance !== undefined && balance > before) {
      motionRef.current?.react({ pose: "love", text: `도토리 +${balance - before}!` });
    }
  }, [balance]);

  const onPointerDown = (e: PointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0) return;
    const foot = moverRef.current!.getBoundingClientRect();
    skipClickRef.current = false;
    grabRef.current = { x: e.clientX, y: e.clientY, dx: foot.left - e.clientX, dy: foot.bottom - e.clientY, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent<HTMLButtonElement>) => {
    const grab = grabRef.current;
    if (!grab) return;
    if (!grab.moved) {
      if (Math.hypot(e.clientX - grab.x, e.clientY - grab.y) < DRAG_START_PX) return;
      grab.moved = true;
      motionRef.current?.dragStart();
    }
    motionRef.current?.dragTo(e.clientX + grab.dx, e.clientY + grab.dy);
  };
  const onPointerEnd = () => {
    if (grabRef.current?.moved) {
      skipClickRef.current = true;
      motionRef.current?.dragEnd();
    }
    grabRef.current = null;
  };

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
    <div ref={laneRef} className={cn("pointer-events-none relative", className)}>
      {/* 점선 땅 (lav, 10px 선 / 8px 간격, 투명도 .7). 방석과 겹치지 않게 방석 오른쪽부터 깐다 */}
      <div
        aria-hidden="true"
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
        <button
          ref={flipRef}
          type="button"
          aria-label="아이모 쓰다듬기. 끌어서 옮길 수도 있어요"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerEnd}
          onPointerCancel={onPointerEnd}
          onClick={() => {
            if (skipClickRef.current) skipClickRef.current = false;
            else petReact("poke");
          }}
          className="pointer-events-auto absolute bottom-0 block cursor-grab touch-none select-none rounded-[12px] active:cursor-grabbing"
          style={{ width: sleepWidth, left: -sleepWidth / 2 }}
        >
          <span ref={hopRef} className="block">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              ref={imgRef}
              src="/aimo/pet/sleep.png"
              alt=""
              draggable={false}
              className="block w-full origin-bottom drop-shadow-[0_3px_0_rgba(124,92,224,.12)]"
            />
          </span>
        </button>
        <span
          ref={bubbleRef}
          role="status"
          className="absolute bottom-3 z-10 whitespace-nowrap rounded-[14px] border-[1.5px] border-lav bg-white px-2.5 py-1 text-[13px] font-bold text-ink opacity-0 transition-opacity"
        />
      </div>
    </div>
  );
}
