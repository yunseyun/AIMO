/** 타임어택이 끝났을 때 나는 짧은 알림음 (두 음). 소리를 켠 사람에게만 들린다 */
export function playChime() {
  const ctx = new AudioContext();
  [660, 880].forEach((freq, i) => {
    const at = ctx.currentTime + i * 0.22;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(0, at);
    gain.gain.linearRampToValueAtTime(0.12, at + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.001, at + 0.5);
    osc.connect(gain).connect(ctx.destination);
    osc.start(at);
    osc.stop(at + 0.5);
  });
  setTimeout(() => void ctx.close(), 1200);
}
