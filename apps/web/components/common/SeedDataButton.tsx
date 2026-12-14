"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { btn } from "@/components/common/button-styles";
import { ApiError } from "@/lib/api/client";
import { seedDemoData } from "@/lib/api/dev";
import { AUTH_REQUIRED } from "@/lib/config";
import { cn } from "@/lib/cn";

/**
 * [예시 데이터 채우기] — 실제 서버 모드에서 데이터가 없을 때만 빈 화면에 둔다.
 * 학기·목표를 만드는 화면(채팅 온보딩)이 붙기 전까지 연동 확인·시연용으로 쓴다.
 * 내 계정 데이터만 지우고 다시 만들므로, 데이터가 이미 있는 화면에는 두지 않는다.
 */
export function SeedDataButton({ className }: { className?: string }) {
  const queryClient = useQueryClient();
  const seed = useMutation({
    mutationFn: seedDemoData,
    // 학기·목표·작업·부하·도토리가 모두 바뀐다
    onSuccess: () => queryClient.invalidateQueries(),
  });

  if (!AUTH_REQUIRED) return null;

  const error = seed.error
    ? seed.error instanceof ApiError && seed.error.status === 404
      ? "서버에서 예시 데이터 기능이 꺼져 있어요. 백엔드에 ENABLE_DEV_ROUTES를 켜 달라고 요청해 주세요."
      : seed.error.message
    : null;

  return (
    <div className={cn("flex flex-col items-center gap-1.5", className)}>
      <button type="button" onClick={() => seed.mutate()} disabled={seed.isPending} className={btn.outline}>
        {seed.isPending ? "채우는 중…" : "예시 데이터 채우기"}
      </button>
      <p className="text-[12px] text-faint">연동 확인용 · 내 계정에 예시 학기·목표·작업을 넣어요</p>
      {error ? (
        <p role="alert" className="text-[12.5px] text-pink-ink">
          {error}
        </p>
      ) : null}
    </div>
  );
}
