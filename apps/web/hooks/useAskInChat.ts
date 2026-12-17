"use client";

import { useRouter } from "next/navigation";
import { useChat } from "@/hooks/useChat";

/**
 * 패널 버튼에서 채팅으로 말하기. 데스크톱은 옆에 채팅이 보이지만,
 * 모바일(860px 미만)은 패널이 채팅을 덮으므로 채팅 화면으로 옮겨 답을 볼 수 있게 한다.
 */
export function useAskInChat() {
  const chat = useChat();
  const router = useRouter();
  return {
    ask: (text: string) => {
      if (chat.send(text) && window.matchMedia("(max-width: 859.98px)").matches) router.push("/chat");
    },
    disabled: chat.isWaiting || chat.isLoading,
  };
}
