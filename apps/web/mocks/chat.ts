import { ApiError } from "@/lib/api/client";
import type { ChatRequest, ChatResponse } from "@/types/api";

/*
 * POST /chat Mock. 백엔드(B2)가 준비되기 전 화면 개발용이다.
 * 응답 형식과 예시 값은 docs/api-spec.md를 따른다.
 * 여기의 키워드 판별은 Mock 전용이다. 실제 의도 해석은 B2의 /chat이 한다 (가이드 §8).
 */

let conversationId: number | null = null;
let messageId = 30;
const failedOnce = new Set<string>();

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

type MockReply = Omit<ChatResponse, "conversation_id" | "message_id">;

function pickReply(message: string): MockReply {
  const text = message.replace(/\s+/g, " ").trim();

  if (/시간.*(줄|밖에|만)|4시간|계획 조정/.test(text)) {
    // api-spec.md "POST /chat 응답 계약" 예시
    return {
      content:
        "이번 주 가용 시간을 4시간으로 기록했어요. 90분짜리 작업 하나를 미루면 남은 작업은 165분이에요. 이대로 조정할까요?",
      ui_blocks: [{ type: "replan_card", ref: { proposal_id: 12 } }],
      mascot: { state: "adjust" },
    };
  }
  if (/절반|반쯤/.test(text)) {
    return {
      content: "유사 서비스 조사를 50%로 기록했어요. 남은 부분은 다음에 이어서 하면 돼요.",
      ui_blocks: [{ type: "task_card", ref: { task_id: 2 } }],
      mascot: { state: "progress" },
    };
  }
  if (/^(끝냈어|다 했어|완료)$/.test(text)) {
    return {
      content: "어떤 작업을 끝냈어요? 주제 후보 정리와 유사 서비스 조사 중에 골라 주세요.",
      ui_blocks: [],
      mascot: { state: "confused" },
    };
  }
  if (/끝냈어|다 했어/.test(text)) {
    return {
      content: "주제 후보 3개 정리를 완료로 기록했어요.",
      ui_blocks: [{ type: "task_card", ref: { task_id: 1 } }],
      mascot: { state: "recorded" },
    };
  }
  if (/^못 했어$/.test(text)) {
    // 대상·사유가 없으면 지어내지 않고 되묻는다 (service-policy 실행 기록 해석 규칙)
    return {
      content: "괜찮아요. 어떤 작업을 못 했는지 알려줄래요? 이유가 있다면 같이 말해 줘도 좋아요.",
      ui_blocks: [],
      mascot: { state: "confused" },
    };
  }
  if (/못 했어|피곤/.test(text)) {
    return {
      content: "괜찮아요. 말씀하신 사유를 그대로 남겨둘게요. 이번 주는 좀 바빴나 봐요. 같이 조정해 볼까요?",
      ui_blocks: [],
      mascot: { state: "rest" },
    };
  }
  if (/회고/.test(text)) {
    return {
      content: "이번 주 기록을 바탕으로 회고를 정리했어요.",
      ui_blocks: [{ type: "review_panel", ref: { week_start: "2026-11-23" } }],
      mascot: { state: "review" },
    };
  }
  if (/목표/.test(text)) {
    return {
      content: "좋아요. 어떤 목표인지 한 문장으로 알려주세요. 언제까지 무엇을 만들고 싶은지 말해 주면 초안을 만들어 볼게요.",
      ui_blocks: [],
      mascot: { state: "goal_setting" },
    };
  }
  return {
    content: "알려줘서 고마워요. 이번 주 계획에 반영할 게 있으면 편하게 말해 주세요.",
    ui_blocks: [],
    mascot: null,
  };
}

export async function mockPostChat(req: ChatRequest): Promise<ChatResponse> {
  await sleep(600 + Math.random() * 600);

  // 오류 화면 확인용: "오류 테스트"는 항상 실패, "한 번 실패"는 처음 한 번만 실패한다.
  if (req.message.includes("오류 테스트")) {
    throw new ApiError(500, "응답을 완료하지 못했습니다.");
  }
  if (req.message.includes("한 번 실패") && !failedOnce.has(req.message)) {
    failedOnce.add(req.message);
    throw new ApiError(0, "서버에 연결하지 못했어요. 네트워크를 확인해 주세요.");
  }

  conversationId = req.conversation_id ?? conversationId ?? 7;
  messageId += 1;
  return { conversation_id: conversationId, message_id: messageId, ...pickReply(req.message) };
}
