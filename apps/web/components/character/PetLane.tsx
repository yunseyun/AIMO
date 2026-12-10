/**
 * 다람쥐 기본 자리(home)인 "길" (가이드 §6.1). 점선 땅 위에 다람쥐가 앉아 있다.
 * 걷기·끌기·반응 같은 행동(§6.3~6.5)과 캐릭터 끄기 설정은 SquirrelWidget 단계에서 붙인다.
 * 포즈 원본을 0.56배(모바일 0.44배)로 그린다 (§6.2). sit.png 원본은 116×92.
 */
export function PetLane() {
  return (
    <div className="relative h-[72px] shrink-0 desk:h-[86px]" aria-hidden="true">
      <div
        className="absolute inset-x-3 bottom-4 h-[2px] opacity-70 desk:inset-x-4"
        style={{
          backgroundImage: "linear-gradient(to right, var(--color-lav) 10px, transparent 10px)",
          backgroundSize: "18px 2px",
        }}
      />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/aimo/pet/sit.png"
        alt=""
        className="absolute bottom-4 left-8 w-[51px] drop-shadow-[0_3px_0_rgba(124,92,224,.12)] desk:left-12 desk:w-[65px]"
      />
    </div>
  );
}
