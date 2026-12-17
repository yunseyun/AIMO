"use client";

import { useCallback, useEffect, useRef, useState, type PointerEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PetToolRing, ringDirection } from "@/components/character/PetToolRing";
import { HOME, PetMotion, poseWidth } from "@/components/character/pet-motion";
import { onPetReact, petReact } from "@/components/character/pet-reactions";
import { AcornIcon } from "@/components/common/icons";
import { openToolNear } from "@/components/tools/open-tool";
import { feedPet, getRewards } from "@/lib/api/tasks";
import { cn } from "@/lib/cn";
import { queryKeys } from "@/lib/query-keys";
import type { ToolId } from "@/stores/tools-store";
import type { Rewards } from "@/types/api";

/** 이만큼 움직이면 누르기가 아니라 끌기로 본다 (가이드 §6.4) */
const DRAG_START_PX = 5;
/** 지나가다 스친 것과 구분하려고 잠깐 머물러야 고리를 연다. 닫을 때는 잠깐 벗어나도 봐준다 */
const MENU_OPEN_MS = 140;
const MENU_CLOSE_MS = 280;
/** 도토리가 떨어져 입에 닿을 때까지 (globals.css pet-feed와 맞춤) */
const FEED_DROP_MS = 420;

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
 * 마우스를 올리면 둘레에 도구 고리(메모장·계산기·먹이주기·달력·타임어택)가 펼쳐진다. 터치·키보드는 누르면 열린다.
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
  /** 도구 고리 방향(도). null = 닫힘 */
  const [menuDir, setMenuDir] = useState<number | null>(null);
  const menuTimerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  /** 마지막으로 누른 도구가 마우스인지. 터치·펜·키보드는 누르면 고리를 연다 */
  const mousePressRef = useRef(false);
  const menuOpen = menuDir !== null;

  const openMenu = useCallback(() => {
    clearTimeout(menuTimerRef.current);
    motionRef.current?.setMenu(true);
    const foot = moverRef.current!.getBoundingClientRect();
    setMenuDir(ringDirection(foot.left, foot.bottom));
  }, []);
  const closeMenu = useCallback(() => {
    clearTimeout(menuTimerRef.current);
    motionRef.current?.setMenu(false);
    setMenuDir(null);
  }, []);
  useEffect(() => () => clearTimeout(menuTimerRef.current), []);

  // 열려 있을 때: 바깥을 누르거나 Esc를 누르면 닫는다
  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: globalThis.PointerEvent) => {
      if (!moverRef.current?.contains(e.target as Node)) closeMenu();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeMenu();
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuOpen, closeMenu]);

  const pickTool = (id: ToolId) => {
    const foot = moverRef.current!.getBoundingClientRect();
    closeMenu();
    openToolNear(id, { x: foot.left, y: foot.bottom });
  };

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

  // 먹이주기. 서버에서 실제로 줄어든 뒤에만 먹는 모습을 보여준다. 고리는 열어 둬서 이어서 줄 수 있다
  const queryClient = useQueryClient();
  const [fedCount, setFedCount] = useState(0);
  /** 더블클릭으로 두 개가 나가지 않게, 다시 그려지기 전에도 막는다 */
  const feedingRef = useRef(false);
  const feed = useMutation({
    mutationFn: feedPet,
    onSuccess: async ({ acorns }) => {
      setFedCount((n) => n + 1);
      setTimeout(() => petReact("fed"), FEED_DROP_MS);
      await queryClient.cancelQueries({ queryKey: queryKeys.rewards });
      queryClient.setQueryData<Rewards>(queryKeys.rewards, (old) => old && { ...old, balance: acorns });
      void queryClient.invalidateQueries({ queryKey: queryKeys.rewards });
    },
    onError: (err) => {
      const status = (err as { status?: number }).status;
      if (status === 409) void queryClient.invalidateQueries({ queryKey: queryKeys.rewards });
      petReact(status === 409 ? "no_acorn" : status === 404 || status === 405 ? "feed_unavailable" : "feed_failed");
    },
    onSettled: () => {
      feedingRef.current = false;
    },
  });
  const onFeed = () => {
    if (feedingRef.current) return;
    if (balance !== undefined && balance < 1) return petReact("no_acorn");
    feedingRef.current = true;
    feed.mutate();
  };

  const onPointerDown = (e: PointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0) return;
    const foot = moverRef.current!.getBoundingClientRect();
    skipClickRef.current = false;
    mousePressRef.current = e.pointerType === "mouse";
    grabRef.current = { x: e.clientX, y: e.clientY, dx: foot.left - e.clientX, dy: foot.bottom - e.clientY, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent<HTMLButtonElement>) => {
    const grab = grabRef.current;
    if (!grab) return;
    if (!grab.moved) {
      if (Math.hypot(e.clientX - grab.x, e.clientY - grab.y) < DRAG_START_PX) return;
      grab.moved = true;
      closeMenu();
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
        onPointerEnter={(e) => {
          if (e.pointerType !== "mouse" || e.buttons !== 0) return;
          clearTimeout(menuTimerRef.current);
          if (!menuOpen) menuTimerRef.current = setTimeout(openMenu, MENU_OPEN_MS);
        }}
        onPointerLeave={(e) => {
          if (e.pointerType !== "mouse") return;
          clearTimeout(menuTimerRef.current);
          menuTimerRef.current = setTimeout(closeMenu, MENU_CLOSE_MS);
        }}
        onBlur={(e) => {
          // Tab으로 고리를 벗어나면 닫는다 (마우스로 다른 곳을 누른 경우는 위에서 처리)
          if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) closeMenu();
        }}
        className={cn("absolute bottom-0 left-0 size-0", menuOpen && "z-20")}
        style={{ transform: `translate(${HOME.x}px, ${-HOME.y}px)` }}
      >
        <button
          ref={flipRef}
          type="button"
          aria-label="아이모 쓰다듬기와 도구 열기. 끌어서 옮길 수도 있어요"
          aria-expanded={menuOpen}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerEnd}
          onPointerCancel={onPointerEnd}
          onClick={(e) => {
            if (skipClickRef.current) {
              skipClickRef.current = false;
              return;
            }
            // 마우스는 올리기만 해도 고리가 열리므로 누르면 쓰다듬기만 한다 (detail 0 = 키보드)
            if (!mousePressRef.current || e.detail === 0) {
              if (menuOpen) return closeMenu();
              openMenu();
            }
            petReact("poke");
          }}
          className="pointer-events-auto absolute bottom-0 z-10 block cursor-grab touch-none select-none rounded-[12px] active:cursor-grabbing"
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
        {menuOpen ? <PetToolRing direction={menuDir} acorns={balance} onFeed={onFeed} onPick={pickTool} /> : null}
        {/* 떨어지는 도토리. 줄 때마다 새로 그려 다시 움직인다 */}
        {fedCount > 0 ? (
          <span key={fedCount} aria-hidden="true" className="absolute bottom-6 left-0.5 z-10 animate-pet-feed">
            <AcornIcon width={18} height={18} />
          </span>
        ) : null}
        <span
          ref={bubbleRef}
          role="status"
          className="absolute bottom-3 z-10 whitespace-nowrap rounded-[14px] border-[1.5px] border-lav bg-white px-2.5 py-1 text-[13px] font-bold text-ink opacity-0 transition-opacity"
        />
      </div>
    </div>
  );
}
