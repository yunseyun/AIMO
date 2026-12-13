/*
 * 머리줄 다람쥐 길의 움직임 (가이드 §6.2~6.3을 머리줄 길에 맞춰 줄임).
 * - 평소에는 방석 위에서 잔다(sleep).
 * - 채팅 입력·전송·AI 답장이 있으면 깨어나 방석에서 내려와 길을 돌아다닌다.
 * - AI가 답을 쓰는 동안은 그 자리에서 think 포즈.
 * - 마지막 활동 뒤 IDLE_MS 동안 조용하면 방석으로 돌아가 다시 잔다.
 * - 길이 좁으면(패널 모드) 방석 위에서 깨어 있는 포즈만 바꾼다.
 * React 상태를 쓰지 않고 DOM을 직접 움직인다 (자주 바뀌는 위치·포즈로 다시 그리지 않도록).
 * 좌표는 발끝 기준: x = 몸 가운데, y = 바닥에서 띄운 높이(px).
 */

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
}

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
  private readonly reduced: boolean;

  constructor(private readonly el: PetElements) {
    this.reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // 포즈를 바꿀 때 깜빡이지 않게 미리 받아 둔다
    for (const pose of Object.keys(POSE_SIZE)) new Image().src = `/aimo/pet/${pose}.png`;
    void this.run();
  }

  dispose() {
    this.alive = false;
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

  // ---------- 루프 ----------

  private async run() {
    while (this.alive) {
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
      await this.wait(rand(2200, 5000));
    }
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
      await this.hopTo(HOME);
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
      this.setPose(pick(["sit", "wave", "hmm"] as const));
    } else if (r < 0.67) {
      await this.walkTo(this.target(range), "run");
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
    if (!this.reduced) {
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
    this.setPose("excited");
  }

  /**
   * 지금 위치에서 points를 차례로 지나 마지막 점으로 이동.
   * interruptible이면 stopWalk()로 그 자리에서 멈출 수 있다 (깡충은 공중에서 멈추지 않게 false).
   */
  private async moveTo(points: Pos[], ms: number, easing: string, interruptible = false) {
    let end = points[points.length - 1];
    const { mover } = this.el;
    if (!this.reduced && ms > 0) {
      const frames = [this.pos, ...points].map((p) => ({ transform: translate(p) }));
      const anim = mover.animate(frames, { duration: ms, easing, fill: "forwards" });
      if (interruptible) {
        this.stopWalk = () => {
          const m = new DOMMatrixReadOnly(getComputedStyle(mover).transform);
          end = { x: m.m41, y: -m.m42 };
          anim.cancel();
        };
      }
      await anim.finished.catch(() => {});
      this.stopWalk = null;
      if (!this.alive) return;
      mover.style.transform = translate(end);
      anim.cancel();
    } else {
      mover.style.transform = translate(end);
    }
    this.pos = { ...end };
  }

  // ---------- 보조 ----------

  private setPose(pose: PetPose) {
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
