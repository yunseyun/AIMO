import type { SVGProps } from "react";

/*
 * 도토리·AI 반짝이 아이콘.
 * TODO: 가이드 §7.2에 따라 프로토타입(AIMO_prototype.html)의 ACORN, SPARK 상수로 교체한다.
 * 지금은 같은 크기·색 규칙을 따르는 임시 도형이다.
 */

export function AcornIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" width={16} height={16} aria-hidden="true" {...props}>
      <path d="M12 3.2c.4 0 .7.3.7.7v1.3c3.6.3 6.5 2.3 6.5 4.6 0 .5-.4.9-.9.9H5.7c-.5 0-.9-.4-.9-.9 0-2.3 2.9-4.3 6.5-4.6V3.9c0-.4.3-.7.7-.7Z" fill="var(--color-acorn-deep)" />
      <path d="M6.2 12h11.6c0 4.6-2.6 8.3-5.8 8.8-3.2-.5-5.8-4.2-5.8-8.8Z" fill="var(--color-acorn)" />
    </svg>
  );
}

export function SparkIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" width={18} height={18} aria-hidden="true" {...props}>
      <path d="M12 2.5c.5 4.6 2.9 7 7.5 7.5-4.6.5-7 2.9-7.5 7.5-.5-4.6-2.9-7-7.5-7.5 4.6-.5 7-2.9 7.5-7.5Z" fill="var(--color-violet)" />
      <path d="M19 15.5c.2 1.7 1.1 2.6 2.8 2.8-1.7.2-2.6 1.1-2.8 2.8-.2-1.7-1.1-2.6-2.8-2.8 1.7-.2 2.6-1.1 2.8-2.8Z" fill="var(--color-lav)" />
    </svg>
  );
}
