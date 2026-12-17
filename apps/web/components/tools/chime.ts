/** 낮은 음 → 높은 음을 한 번으로 쳐서 세 번 */
const NOTES = [660, 880];
const REPEAT = 3;
const REPEAT_EVERY_S = 1;

/** 타임어택이 끝났을 때 나는 알림음 (약 3초). 소리를 켠 사람에게만 들린다 */
export function playChime() {
  const ctx = new AudioContext();
  const begin = ctx.currentTime + 0.05;
  for (let round = 0; round < REPEAT; round++) {
    NOTES.forEach((freq, i) => {
      const at = begin + round * REPEAT_EVERY_S + i * 0.22;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0, at);
      gain.gain.linearRampToValueAtTime(0.12, at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, at + 0.5);
      osc.connect(gain).connect(ctx.destination);
      osc.start(at);
      osc.stop(at + 0.5);
      // 마지막 음이 끝나면 정리한다
      if (round === REPEAT - 1 && i === NOTES.length - 1) osc.onended = () => void ctx.close();
    });
  }
}
