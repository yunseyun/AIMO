/*
 * 머리줄 다람쥐 길의 움직임 (가이드 §6.2~6.3을 머리줄 길에 맞춰 줄임).
 * - 평소에는 방석 위에서 잔다(sleep).
 * - 채팅 입력·전송·AI 답장이 있으면 깨어나 방석에서 내려와 길을 돌아다닌다.
 * - AI가 답을 쓰는 동안은 그 자리에서 think 포즈.
 * - 마지막 활동 뒤 IDLE_MS 동안 조용하면 방석으로 돌아가 다시 잔다.
 * - 길이 좁으면(패널 모드) 방석 위에서 깨어 있는 포즈만 바꾼다.
 * - 반응(react): 하던 이동을 멈추고 포즈 + 말풍선을 잠깐 보여준다.
 * - 끌기(drag): 손을 따라오다가 놓으면 가까운 길이나 방석에 내려앉는다. 채팅을 가리는 자리에는 두지 않는다 (service-policy).
 * - 도구 고리(setMenu): 고리가 열려 있는 동안 그 자리에 멈춰 선다.
 * 급한 일(끌기·반응·AI 입력 중)이 끼어들면 진행 중인 이동은 반드시 끝난 것으로 처리해 루프가 멈추지 않게 한다.
 * React 상태를 쓰지 않고 DOM을 직접 움직인다 (자주 바뀌는 위치·포즈로 다시 그리지 않도록).
 * 좌표는 발끝 기준: x = 몸 가운데, y = 바닥에서 띄운 높이(px).
 */

import { reactionFor, type Reaction } from "@/components/character/pet-reactions";

const SCALE = 0.44;
const POSE_SIZE = {
  sleep: [144, 110],
  sit: [116, 92],
  walk: [160, 127],
  run: [152, 104],
  wave: [146, 119],
  hmm: [161, 121],
  think: [145, 124],
  jump: [148, 146],
  excited: [142, 122],
  study: [158, 108],
  plan: [179, 121],
  check: [167, 113],
  love: [149, 107],
  fight: [135, 135],
  partner: [151, 115],
  heok: [144, 121],
  didit: [157, 114],
  together: [150, 104],
  replan: [137, 110],
  flag: [172, 115],
  trophy: [168, 118],
  step: [151, 120],
  takerest: [152, 92],
} as const;
export type PetPose = keyof typeof POSE_SIZE;

/** 방석 위 자리 (PetLane의 방석 위치와 맞춤) */
export const HOME = { x: 37, y: 22 };
/** 점선 땅 높이 */
const GROUND_Y = 6;
/** 땅이 시작하는 x (방석 오른쪽 끝) */
const GROUND_START = 78;
const HALF = 36;
const WALK_PX_PER_S = 55;
const RUN_PX_PER_S = 170;
const IDLE_MS = 15_000;
/** 반응 포즈·말풍선을 보여주는 시간 */
const REACT_MS = 2600;
/** 끄는 동안 벗어날 수 있는 높이 (길 바닥 기준) */
const LIFT = { min: -60, max: 110 };

interface Pos {
  x: number;
  y: number;
}

export interface PetElements {
  lane: HTMLElement;
  mover: HTMLElement;
  flip: HTMLElement;
  hop: HTMLElement;
  img: HTMLImageElement;
  bubble: HTMLElement;
}

const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v));
const rand = (a: number, b: number) => a + Math.random() * (b - a);
const pick = <T,>(xs: readonly T[]) => xs[Math.floor(Math.random() * xs.length)];
const translate = (p: Pos) => `translate(${p.x}px, ${-p.y}px)`;

export function poseWidth(pose: PetPose) {
  return Math.round(POSE_SIZE[pose][0] * SCALE);
}

export class PetMotion {
  private alive = true;
  private asleep = true;
  private pos: Pos = { ...HOME };
  private thinking = false;
  private lastActivity = 0;
  private kickers: (() => void)[] = [];
  /** 걷는 중이면 그 자리에서 멈추게 하는 함수 */
  private stopWalk: (() => void) | null = null;
  /** 이동 중이면(깡충 포함) 그 자리에서 멈추게 하는 함수. 끌기 시작할 때 쓴다 */
  private abortMove: (() => void) | null = null;
  private reaction: Reaction | null = null;
  /** 반응 포즈를 유지할 때까지의 시각 */
  private holdUntil = 0;
  private dragging = false;
  /** 놓은 뒤 내려앉을 자리 */
  private dropTo: Pos | null = null;
  /** 도구 고리가 열려 있는지 */
  private menuOpen = false;
  private bubbleTimer: ReturnType<typeof setTimeout> | undefined;
  private readonly reduced: boolean;

  constructor(private readonly el: PetElements) {
    this.reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // 포즈를 바꿀 때 깜빡이지 않게 미리 받아 둔다
    for (const pose of Object.keys(POSE_SIZE)) new Image().src = `/aimo/pet/${pose}.png`;
    void this.run();
  }

  dispose() {
    this.alive = false;
    clearTimeout(this.bubbleTimer);
    this.kick();
    this.el.mover.getAnimations().forEach((a) => a.cancel());
  }

  /** 채팅 입력·전송·답장 같은 활동 */
  wake() {
    this.lastActivity = Date.now();
    this.kick();
  }

  setThinking(value: boolean) {
    if (value === this.thinking) return;
    this.thinking = value;
    this.lastActivity = Date.now();
    // AI가 답을 쓰기 시작하면 걷던 자리에서 멈추고 생각한다
    if (value) this.stopWalk?.();
    this.kick();
  }

  /** 도구 고리를 여닫을 때. 열려 있으면 고리가 움직이지 않게 제자리에 선다 */
  setMenu(open: boolean) {
    if (open === this.menuOpen) return;
    this.menuOpen = open;
    this.lastActivity = Date.now();
    if (open) this.stopWalk?.();
    this.placeBubble();
    this.kick();
  }

  /** 포즈와 말풍선으로 반응한다. 끄는 중이면 무시한다 */
  react(reaction: Reaction) {
    if (this.dragging) return;
    this.reaction = reaction;
    this.lastActivity = Date.now();
    this.stopWalk?.();
    this.kick();
  }

  /** 끌기 시작: 하던 동작을 멈추고 들린다 */
  dragStart() {
    this.abortMove?.();
    this.reaction = null;
    this.holdUntil = 0;
    this.hideBubble();
    this.setPose("jump");
    this.dragging = true;
    this.asleep = false;
    this.el.img.classList.remove("animate-pet-walk", "animate-pet-run");
    this.el.img.style.filter = "drop-shadow(0 10px 8px rgba(43,42,74,.18))";
    this.kick();
  }

  /** 발끝을 화면 좌표로 옮긴다. 길 폭 안에서만 움직인다 */
  dragTo(clientX: number, clientY: number) {
    if (!this.dragging) return;
    const lane = this.el.lane.getBoundingClientRect();
    this.pos = {
      x: clamp(clientX - lane.left, HOME.x, Math.max(HOME.x, lane.width - HALF)),
      y: clamp(lane.bottom - clientY, LIFT.min, LIFT.max),
    };
    this.el.mover.style.transform = translate(this.pos);
  }

  /** 놓기: 방석 근처거나 길이 좁으면 방석으로, 아니면 그 아래 길로 */
  dragEnd() {
    if (!this.dragging) return;
    this.dragging = false;
    this.el.img.style.filter = "";
    const range = this.groundRange();
    const onHome = !range || this.pos.x < GROUND_START + 8;
    this.dropTo = onHome ? { ...HOME } : { x: clamp(this.pos.x, range[0], range[1]), y: GROUND_Y };
    this.reaction = reactionFor(onHome ? "home" : "dropped");
    this.lastActivity = Date.now();
    this.kick();
  }

  // ---------- 루프 ----------

  private async run() {
    while (this.alive) {
      if (this.dragging) {
        await this.wait(60_000);
        continue;
      }
      if (this.dropTo) {
        const to = this.dropTo;
        this.dropTo = null;
        await this.moveTo([to], 60 + Math.abs(this.pos.y - to.y) * 2, "ease-in");
        continue;
      }
      if (this.reaction) {
        const { pose, text } = this.reaction;
        this.reaction = null;
        this.asleep = false;
        this.face(1);
        this.setPose(pose);
        this.say(text);
        this.holdUntil = Date.now() + REACT_MS;
        void this.hopInPlace();
        continue;
      }
      const hold = this.holdUntil - Date.now();
      if (hold > 0) {
        // 글자를 치는 등 다른 활동이 생겨도 반응은 끝까지 보여준다
        await this.wait(hold);
        continue;
      }
      if (this.menuOpen) {
        this.asleep = false;
        this.face(1);
        this.setPose(this.thinking ? "think" : "wave");
        await this.wait(60_000);
        continue;
      }
      const wantAwake = this.thinking || Date.now() - this.lastActivity < IDLE_MS;
      if (this.asleep) {
        if (wantAwake) await this.wakeUp();
        else await this.wait(60_000);
        continue;
      }
      if (!wantAwake) {
        await this.goHome();
        continue;
      }
      if (this.thinking) {
        this.setPose("think");
        await this.wait(60_000);
        continue;
      }
      await this.idleAction();
      // 움직이는 동안 들어온 일은 기다리지 않고 바로 처리한다
      if (!this.urgent()) await this.wait(rand(2200, 5000));
    }
  }

  /** 쉬는 행동보다 먼저 처리할 일이 있는지 */
  private urgent() {
    return this.dragging || this.dropTo !== null || this.reaction !== null || this.thinking || this.menuOpen;
  }

  private async wakeUp() {
    this.asleep = false;
    if (this.groundRange()) {
      await this.hopTo({ x: GROUND_START + HALF + 6, y: GROUND_Y });
    } else {
      this.setPose("sit");
    }
  }

  private async goHome() {
    if (this.onGround()) {
      // 멀리 있으면 뛰어서 돌아간다
      const homeX = GROUND_START + HALF;
      await this.walkTo(homeX, this.pos.x - homeX > 150 ? "run" : "walk");
      if (this.urgent()) return;
      await this.hopTo(HOME);
      if (this.urgent()) return;
    }
    this.face(1);
    this.setPose("sleep");
    this.asleep = true;
  }

  private async idleAction() {
    const range = this.groundRange();
    // 길 폭이 바뀌었을 때(패널 열고 닫기) 자리 맞추기
    if (range && !this.onGround()) return this.hopTo({ x: range[0], y: GROUND_Y });
    if (!range && this.onGround()) return this.hopTo(HOME);
    if (!range) return this.setPose(pick(["sit", "wave", "hmm", "study"] as const));

    const r = Math.random();
    if (r < 0.55) {
      await this.walkTo(this.target(range), "walk");
      if (this.urgent()) return;
      this.setPose(pick(["sit", "wave", "hmm"] as const));
    } else if (r < 0.67) {
      await this.walkTo(this.target(range), "run");
      if (this.urgent()) return;
      this.setPose("excited");
    } else if (r < 0.77) {
      await this.jumpInPlace();
    } else {
      this.setPose(pick(["study", "plan", "check"] as const));
    }
  }

  // ---------- 동작 ----------

  /** 지금 자리에서 40~220px 떨어진 길 위 지점 */
  private target([min, max]: [number, number]) {
    const lo = Math.max(min, this.pos.x - 220);
    const hi = Math.min(max, this.pos.x + 220);
    for (let i = 0; i < 5; i++) {
      const x = rand(lo, hi);
      if (Math.abs(x - this.pos.x) >= 40) return x;
    }
    return this.pos.x < (min + max) / 2 ? max : min;
  }

  private async walkTo(x: number, gait: "walk" | "run") {
    const dx = x - this.pos.x;
    if (Math.abs(dx) < 1) return;
    this.face(dx < 0 ? -1 : 1);
    this.setPose(gait);
    this.el.img.classList.add(gait === "walk" ? "animate-pet-walk" : "animate-pet-run");
    const speed = gait === "walk" ? WALK_PX_PER_S : RUN_PX_PER_S;
    await this.moveTo([{ x, y: this.pos.y }], (Math.abs(dx) / speed) * 1000, "linear", true);
    this.el.img.classList.remove("animate-pet-walk", "animate-pet-run");
  }

  /** 방석 ↔ 땅 사이를 포물선으로 깡충 */
  private async hopTo(to: Pos) {
    const from = this.pos;
    this.face(to.x < from.x ? -1 : 1);
    this.setPose("jump");
    const top = { x: (from.x + to.x) / 2, y: Math.max(from.y, to.y) + 16 };
    await this.moveTo([top, to], 520, "ease-in-out");
    this.setPose("sit");
  }

  private async jumpInPlace() {
    this.setPose("jump");
    await this.hopInPlace();
    if (!this.urgent()) this.setPose("excited");
  }

  private async hopInPlace() {
    if (this.reduced) return;
    await this.el.hop
      .animate(
        [
          { transform: "translateY(0)" },
          { transform: "translateY(-16px)", offset: 0.35 },
          { transform: "translateY(0)", offset: 0.7 },
          { transform: "translateY(-4px)", offset: 0.85 },
          { transform: "translateY(0)" },
        ],
        { duration: 550, easing: "ease-out" },
      )
      .finished.catch(() => {});
  }

  /**
   * 지금 위치에서 points를 차례로 지나 마지막 점으로 이동.
   * interruptible이면 stopWalk()로 그 자리에서 멈출 수 있다 (깡충은 공중에서 멈추지 않게 false).
   */
  private async moveTo(points: Pos[], ms: number, easing: string, interruptible = false) {
    if (this.dragging) return;
    let end = points[points.length - 1];
    const { mover } = this.el;
    if (!this.reduced && ms > 0) {
      const frames = [this.pos, ...points].map((p) => ({ transform: translate(p) }));
      const anim = mover.animate(frames, { duration: ms, easing, fill: "forwards" });
      this.abortMove = () => {
        const m = new DOMMatrixReadOnly(getComputedStyle(mover).transform);
        end = { x: m.m41, y: -m.m42 };
        anim.cancel();
      };
      if (interruptible) this.stopWalk = this.abortMove;
      await anim.finished.catch(() => {});
      this.stopWalk = null;
      this.abortMove = null;
      // 끌기가 시작됐으면 자리는 손이 정한다
      if (!this.alive || this.dragging) return;
      mover.style.transform = translate(end);
      anim.cancel();
    } else {
      mover.style.transform = translate(end);
    }
    this.pos = { ...end };
  }

  // ---------- 보조 ----------

  private say(text: string) {
    const { bubble } = this.el;
    bubble.textContent = text;
    this.placeBubble();
    bubble.style.opacity = "1";
    clearTimeout(this.bubbleTimer);
    this.bubbleTimer = setTimeout(() => this.hideBubble(), REACT_MS);
  }

  /** 말풍선 자리. 오른쪽에 자리가 없으면 왼쪽, 도구 고리가 열려 있으면 고리를 가리지 않게 발밑 */
  private placeBubble() {
    const { bubble, lane } = this.el;
    const gap = HALF + 4;
    const fitsRight = this.pos.x + gap + bubble.offsetWidth <= lane.clientWidth;
    const below = this.menuOpen;
    bubble.style.left = below ? `${-bubble.offsetWidth / 2}px` : fitsRight ? `${gap}px` : "";
    bubble.style.right = below || fitsRight ? "" : `${gap}px`;
    bubble.style.bottom = below ? "-34px" : "";
  }

  private hideBubble() {
    clearTimeout(this.bubbleTimer);
    this.el.bubble.style.opacity = "0";
  }

  private setPose(pose: PetPose) {
    // 끄는 동안에는 들린 포즈를 유지한다
    if (this.dragging) return;
    const w = poseWidth(pose);
    const { flip, img } = this.el;
    flip.style.width = `${w}px`;
    flip.style.left = `${-w / 2}px`;
    img.src = `/aimo/pet/${pose}.png`;
  }

  /** 원본은 오른쪽을 본다. 왼쪽으로 갈 때 좌우 반전 */
  private face(dir: 1 | -1) {
    this.el.flip.style.transform = dir === -1 ? "scaleX(-1)" : "";
  }

  private onGround() {
    return this.pos.y <= GROUND_Y + 1 && this.pos.x > GROUND_START;
  }

  /** 다람쥐가 설 수 있는 x 범위. 너무 좁으면 null */
  private groundRange(): [number, number] | null {
    const min = GROUND_START + HALF;
    const max = this.el.lane.clientWidth - HALF;
    return max - min >= 30 ? [min, max] : null;
  }

  /** ms만큼 기다리되, 활동이 생기면 바로 깬다 */
  private wait(ms: number) {
    return new Promise<void>((resolve) => {
      const done = () => {
        clearTimeout(timer);
        resolve();
      };
      const timer = setTimeout(() => {
        this.kickers = this.kickers.filter((k) => k !== done);
        resolve();
      }, ms);
      this.kickers.push(done);
    });
  }

  private kick() {
    const kickers = this.kickers;
    this.kickers = [];
    kickers.forEach((k) => k());
  }
}
