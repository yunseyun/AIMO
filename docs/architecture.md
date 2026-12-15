# 아키텍처

## 구성

```
Frontend (Next.js) ──HTTPS──▶ Backend API (FastAPI)
                                ├─ routers   : 얇은 HTTP 계층 (인증 의존성, 입력 검증)
                                ├─ services  : 비즈니스 로직·검증·트랜잭션 (B1)
                                ├─ agents    : 맥락 조회 → 의도 판단 → 도구 선택 → 결과 검증 (B2)
                                │     └─ tools = services 함수 호출 (DB 직접 접근 금지)
                                ├─ repositories : DB 조회·저장, 세션·user_id를 받아 사용 (B1)
                                └─ models    : SQLAlchemy ─▶ PostgreSQL (Supabase)
Auth: Supabase 인증 (프론트 로그인 → JWT → FastAPI가 검증)
LLM : BAZE API Gateway (학교 제공 AI API)
      └─ OpenAI Python SDK + Responses API
         ├─ real : 실제 AI 모델 호출
         └─ mock : 테스트용 응답 반환
```

- 학교에서 제공하는 BAZE API Gateway를 사용하며, OpenAI 호환 SDK를 통해 모델을 호출한다.

- 기본 텍스트 생성은 `app/agents/llm_provider.py`의 `generate_response()`를 사용한다.
- B2-01에서는 GPT-5.2 모델의 기본 텍스트 응답, 오류 처리, Mock 실행 모드 및 자동화 테스트를 검증하였다.
- Chat API는 `app/agents/chat_runtime.py`의 `build_chat_agent()`를 통해 실행 환경을 구성한다.
- 실제 BAZE API를 사용한 Function Calling, 주간 작업 조회, 조회 결과 기반 응답 생성 및 대화 맥락 활용을 검증하였다.
- 스트리밍 응답과 구조화된 계획 데이터의 실제 서비스 연동은 후속 개발 단계에서 진행한다.
- 아래의 대화형 온보딩 구조는 변경안이다. 현재 구현과 구분하며 `domain-design.md`, `data-model.md` 7.1~7.3, `api-spec.md`의 대화형 온보딩 계약을 따른다.


- 처음부터 멀티 에이전트를 만들지 않는다. **하나의 에이전트가 실제 데이터를 정확히 조회·수정**하는 구조를 먼저 완성한다. 워크플로가 복잡해지면 LangGraph를 검토한다.
- 하나의 FastAPI 앱 안에서 모듈별로 분리하고, 필요해질 때만 별도 서버/작업 큐로 분리한다.
- 핵심 기억은 자유 텍스트 검색이 아니라 **구조화 데이터**(목표·작업·실행 기록·기억)에 둔다. 별도 Vector DB/RAG는 쓰지 않는다.
- 모든 대화를 매번 통째로 모델에 넣지 않는다. **현재 작업에 필요한 정보만 조회·요약**해서 전달한다(개인화 정확성과 비용 관리).


## 현재 Chat API 실행 구조

```text
Frontend / Swagger
        |
        v
POST /chat
        |
        +-- 사용자 인증 및 대화 소유권 검증
        +-- 최근 대화 메시지 조회
        |
        v
Chat Runtime
        |
        +-- MockChatLLM / BazeAgentLLM
        +-- 사용자별 Real Tool Registry
        |
        v
AgentOrchestrator
        |
        v
ToolExecutor
        |
        v
Real Tools
        |
        v
Async Bridge
        |
        v
Backend Services
        |
        v
Database
```

- 동기 방식의 AI Agent와 비동기 방식의 서비스 백엔드는 `async_bridge.py`를 통해 연결한다.
- DB 세션과 인증된 사용자 ID는 서버에서 전달하며 LLM이 직접 지정하지 않는다.
- Real Registry는 채팅 요청마다 생성한다.
- AI 도구는 서비스 백엔드 함수를 호출하며 DB에 직접 접근하지 않는다.
- Mock Tool과 Real Tool은 기존 서비스 백엔드의 작업 스키마를 재사용한다.
- Real Registry에는 현재 읽기 도구만 등록하며 미연동 변경 도구는 실행하지 않는다.
- 사용자 메시지와 AI 응답은 `conversation_service.save_chat_turn()`으로 원자적으로 저장한다.
- LLM 호출은 메시지 저장 트랜잭션 밖에서 실행한다.
- 동일 대화의 최근 메시지 최대 10개를 맥락으로 사용한다.

현재 구현은 기본 채팅과 실제 작업 조회를 위한 연동이며, 아래 전체 에이전트 처리 흐름은 후속 개발을 포함한 목표 구조이다.

- 현재 `routers/chat.py`는 `build_chat_agent()`로 생성한 `AgentOrchestrator.run()`을 호출한다. `run_turn()`은 별도로 구현되어 있으며 `GoalConversationContext`와 `PlannerTurnInput`을 호출자로부터 받는다. 현재 Chat Runtime은 `GoalSettingService`, `GoalRouter`, `PlannerService`를 주입하지 않는다.
- 현재 `save_chat_turn()`과 `ChatResponse`는 UI 블록을 빈 배열로 처리한다. 학기·목표 초안 저장, 명시적 확정 action, AI 첫 메시지 전용 API는 아직 구현되지 않았다.
- 프론트의 최신 `AuthGate`는 실제 서버 모드에서 로그인 세션을 확인하고, 사용자가 변경되면 캐시를 비운다. `AppShell`은 학기가 없으면 헤더의 학기 표시를 생략하지만 채팅을 차단하지 않는다. 이 인증 구조와 채팅 중심 레이아웃은 유지한다.

## 대화형 온보딩 아키텍처 (변경안)

별도의 필수 `/start` 페이지를 두지 않는다. 인증 이후 채팅에서 AI가 학기 정보를 수집하고, 학기 카드와 목표·계획 카드를 통해 사용자에게 최종 확인을 받는다. 기존 단일 `AgentOrchestrator`, Goal Setting, Planner, 서비스 백엔드를 재사용하며 별도의 학기 Agent나 서버를 추가하지 않는다.

```text
Frontend (AuthGate → ChatPanel / AppShell)
  │  POST /chat/start, POST /chat (message, action?)
  ▼
Chat Router (인증·요청 검증·대화 소유권)
  │  B1 서비스에서 현재 학기·계획 버전·대화 상태·후속 질문 조회
  ├─ start : 첫 AI 메시지 / 목표 완료·학기 종료 재확인 판단
  ├─ action: 확정·수정·취소 (LLM 분류 우회)
  └─ message: 자연어 대화 및 정보 수집
        ▼
Chat Runtime → 단일 AgentOrchestrator
  ├─ 학기 정보 수집 (신규 로직: 질문·추출·확인)
  ├─ GoalRouter + GoalSettingService (기존)
  ├─ PlannerService (기존)
  └─ 일반 대화 / 기존 도구 호출 (run)
        │  구조화된 응답·상태·초안 후보 / 실행 요청
        ▼
B1 Services (Async Bridge 또는 비동기 라우터에서 호출)
  ├─ 대화 상태·초안·메시지 저장 및 후속 질문 기록 (신규 계약)
  ├─ 학기 생성·수정·재사용 확정 (기존 로직 재사용)
  ├─ 목표·마일스톤·작업 일괄 확정 (신규 계약)
  └─ 주차별 가용 시간·부하 검증 (기존 규칙)
        ▼
Repositories → PostgreSQL / Supabase
        │  검증된 저장 결과 및 카드 데이터
        ▼
ChatResponse → semester_card / goal_card / roadmap / task_card
```

### 1. 채팅 진입과 학기 정보 수집

- 프론트는 로그인 후 기존 대화 목록/선택 ID를 확인하고 `POST /chat/start`를 호출한다. 사용자·`request_id` 단위로 중복 시작 요청을 처리한다. 새 메시지가 필요하지 않으면 `assistant_message: null`을 반환한다.
- 서버가 `today_kst()` 기준 현재 학기와 미처리 재확인 사유를 조회한다. 현재 학기는 기존 B1 규칙(종료일이 오늘 이후 또는 오늘인 학기 중 시작일이 가장 빠른 학기)을 유지한다. 학기 없음·목표 달성·학기 종료가 질문의 계기다. 동시에 발생하면 학기 종료를 우선하며 같은 이벤트에 반복 질문하지 않는다.
- 학기가 없으면 AI가 이름·시작일·종료일을 대화로 수집한다. 이미 답한 내용을 다시 묻지 않고 모호한 날짜만 확인한다. 일반 대화나 과거 기록 조회는 학기 정보가 없다고 일괄 차단하지 않으며, 목표·계획 확정에는 유효한 학기가 필요하다.
- 학기 정보가 완성되면 서버가 검증한 `semester_card`(`pending`, `draft_id`, `mode=create/update/reuse`)를 보낸다. 카드에서 수정한 값은 `revise_semester_draft`로 검증하여 새 초안을 만들고, `confirm_semester_draft`를 받아야 실제 학기 생성·수정 또는 재사용 확정을 수행한다. 기존 학기 수정의 영향 검증을 유지한다.
- 동일 학기는 재사용한다. 학기 종료 후에는 다음 학기를 확인하거나 새 학기를 수집한다. 다른 진행 중 목표와 이전 학기의 기록은 유지하며 미완료 목표를 임의로 종료하거나 이월하지 않는다. 첫 AI 질문 및 재확인 메시지는 실제 assistant 메시지로 저장한다(가짜 사용자 메시지 금지).

### 2. 목표 설정과 계획 초안

- `chat_runtime.py`는 mock/real 모드에 맞는 Goal Router, Goal Setting, Planner 의존성을 구성한다. 기존 `run()`은 일반 채팅과 도구 호출 경로로 유지하고 목표 관련 자연어 처리에는 `run_turn()`을 연동한다. 학기 수집 및 명시적 action 처리는 기존 `run_turn()`에 없는 신규 통합 로직이다.
- `GoalConversationContext` 및 학기 수집 상태는 대화별 `Conversation.agent_state`를 검증해 복원한다. `state_version`으로 오래된 상태 덮어쓰기를 막는다. 최근 메시지 최대 10개는 대화 맥락이며 승인할 초안의 원본으로 사용하지 않는다.
- Goal Setting의 목표 후보·완료 기준·기한 등 필수 정보를 수집하고 Planner에 현재 학기 기간, 기존 작업, 주차별 가용 시간 등을 전달한다. 가까운 1~2주의 작업과 월별 마일스톤을 생성한다. 미래 학기는 `max(오늘, 학기 시작일)`을 계획 기준일로 사용하도록 Planner 검증·주차 계산을 함께 수정한다(변경안).
- 사용자가 명확히 알려준 가용 시간은 주차별로 `source=chat`으로 기록한다. 다른 주로 자동 복사하거나 추정값을 확정값으로 저장하지 않는다. 가용 시간이 없으면 검증 불가로 표시한다. 기존 기본 패턴·지난주 제안값 규칙과 재계획 승인 정책을 유지한다.
- Goal Setting과 Planner의 결과를 결합하고 `GoalCreate` 형식으로 검증한다. 기존 작업과 새 목표 전체의 주차별 합산 부하를 확인한 후 서버가 `OnboardingDraft`를 생성한다. 목표·마일스톤·작업은 아직 업무 테이블에 저장하지 않는다. 여러 목표는 하나의 `goal_card`(`pending`, `draft_id`, `goals[]`)로 전달한다. 우선순위는 MVP에서 표시·계획용 메타데이터로만 사용한다.

### 3. 확정·수정·취소와 저장 경계

- `ChatRequest.action`이 있으면 자연어 분류보다 우선 처리한다. 버튼의 메시지 문구나 클라이언트가 다시 보낸 카드 내용이 아니라 서버가 보관한 `draft_id`와 payload를 사용한다. MVP에서 학기·목표 저장은 명시적 확정 action으로만 수행한다.
- B1은 인증 사용자와 대화 소유권, 초안 종류·상태·학기, 최신 학기 스냅샷과 계획 버전·부하를 재검증한다. 수정 시 이전 초안을 `superseded`로 닫고, 취소 시 `rejected`로 닫는다. 유효하지 않은 수정은 기존 초안을 닫지 않는다. 확정 가능한 초안은 대화별 최대 하나다.
- 목표 확정은 기존 `goal_service.create_goal()`의 내부 생성·검증 로직을 재사용하는 신규 B1 일괄 서비스로 처리한다. 기존 단일 목표 함수는 자체 `db.begin()`을 사용하므로 여러 번 호출하는 방식으로 전체 트랜잭션을 구성하지 않는다.
- 학기 확정 또는 전체 목표·마일스톤·작업 저장과 `OnboardingDraft.status=saved` 및 실제 결과 ID 기록을 같은 트랜잭션으로 처리한다. 잠금/조건부 갱신으로 동시 확정을 제어하며 동일한 `saved` 초안의 재확정은 기존 결과를 반환한다. 저장 실패 시 부분 저장을 롤백한다. 최신 상태가 달라 재확인이 필요하면 저장하지 않고 새 초안 또는 `409`로 안내한다.
- 상태·초안·해당 메시지·카드의 일반 갱신은 B1에서 원자적으로 처리한다. 확정 결과가 커밋된 뒤 응답 메시지 전달에 실패해도 `draft_id`로 실제 결과를 복구한다. LLM 호출은 DB 쓰기 트랜잭션 밖에서 수행하며 동일 AsyncSession을 동시 사용하지 않는다.
- 실제 저장 성공 이후에만 `saved` 카드와 `goal_ids`/`semester_id`를 반환한다. 목표 저장 후 필요한 `roadmap`, `task_card`를 실제 ID로 반환하고 프론트가 목표·로드맵·주간 작업·부하를 다시 조회한다. 학기 확정 후 헤더의 학기 정보도 갱신한다.

### 4. 대화 상태와 서비스 경계

| 모듈 | 변경 책임 | 담당 |
|---|---|---|
| `apps/web/components/auth/AuthGate.tsx`, 채팅 UI 및 API 클라이언트 | 기존 인증 유지, `/chat/start`, 학기·목표 카드, action 요청, 저장 후 캐시 갱신 | F |
| `app/routers/chat.py`, `app/schemas/chat.py`, `app/schemas/conversation.py` | 시작·채팅·action 요청 검증 및 UI 블록 응답, 인증·오류 처리 | B2 + B1 |
| `app/agents/chat_runtime.py`, `orchestrator.py` | 기존 Goal Setting·Planner 의존성 주입, 자연어·학기 수집·확정 흐름 통합 | B2 |
| `app/agents/goal_setting.py`, `goal_state.py`, `goal_draft.py`, `planner.py`, `planner_state.py` | 기존 상태·초안 로직 재사용, 구조화된 계획/카드 후보 반환 | B2 |
| 학기 정보 수집 모듈·스키마·프롬프트 (신규) | 학기 질문·정보 추출·모호한 값 확인 | B2 |
| `app/agents/tools/` 및 `async_bridge.py` | 인증된 사용자·서버 세션을 사용하는 서비스 연결, 읽기/변경 경계 유지 | B2 + B1 |
| `app/services/conversation_service.py` 및 신규 초안/확정 서비스 | 대화 상태·메시지·초안·후속 질문 저장, 시작 중복 방지, 확정 검증 및 결과 복구 | B1 + B2 |
| `app/services/semester_service.py`, `goal_service.py`, 가용 시간 서비스 | 기존 업무 로직 재사용, 일괄 확정 트랜잭션 및 최신 상태 검증 | B1 |
| `app/models/`, `app/repositories/`, Alembic 마이그레이션 | `agent_state`, `state_version`, `OnboardingDraft`, `OnboardingFollowup` 등 영속화 및 제약/RLS | B1 |

- 신규 서비스의 함수명과 세부 시그니처는 `b1-service-functions.md`에서 합의한다. B2의 동기 Agent에서 서비스가 필요하면 기존 Async Bridge를 사용하고, 명시적 action 등 비동기 HTTP 계층에서 처리하는 경우에는 B1 서비스를 직접 await할 수 있다. 어느 경우에도 B2가 ORM/Repository로 업무 데이터를 직접 변경하지 않는다.
- 기존 Real Tool Registry의 읽기 도구는 유지한다. 모델이 임의로 학기·목표 저장 함수를 호출해 확정을 우회하지 않도록 저장은 명시적 action의 서버 제어 경로로 제한한다.
- 대화별 수집 상태, 사용자별 `OnboardingFollowup`, 서버 초안의 저장 규칙은 `data-model.md` 7.1~7.3을 따른다. 과거 메시지 카드의 확정 가능 여부는 서버의 초안 상태 조회 API로 판별한다.

### 5. 연동 검증 순서

1. 기존 채팅과 Goal Setting/Planner 연결 및 기존 읽기 Tool 회귀 테스트.
2. 대화 상태 복원, 학기 수집·시작 중복 방지, `semester_card` 표시·수정·확정 검증.
3. Planner 결과를 포함한 `goal_card` 생성, 상태·메시지 저장, 새로고침 복원 검증.
4. 명시적 action, 일괄 저장, 중복 확정·동시 확정·권한 위반·오래된 초안·부분 실패 검증.
5. 목표 달성·학기 종료 후 재확인, 기존 목표·기록 보존, 미래 학기·주차별 가용 시간 검증.
6. mock/real 응답 계약 일치와 프론트 캐시 갱신·통합 테스트. 실제 구현 완료 전에는 운영 완료로 표시하지 않는다.

## 에이전트 처리 흐름 (사용자 메시지 1건)

1. 메시지 수신 → 2. 관련 상태 조회(목표·활성 작업·일정/가용 시간·최근 대화·관련 기억)
3. 의도 파악(완료 기록 / 일정 변화 / 재계획 / 회고 등) → 4. 실행 후보 생성(Tool Planning)
5. 검증·승인 판단(대상 작업 확인, 시간 검증, 변경 범위에 따른 승인 요구)
6. 실행(명확한 기록 저장, 조정안 생성, 승인된 변경 적용) → 7. 응답(스트리밍) + UI 블록 생성

LLM이 하는 일과 코드가 하는 일의 분담:

| LLM | 코드/데이터 시스템 |
|---|---|
| 의도·맥락 해석, 필요한 질문 선택 | 목표/작업/일정/기록의 정합성 유지 |
| 목표 분해, 조정안 구상, 추천 이유 설명 | 일정 충돌·가용 시간·여유 시간 계산 |
| 발화에서 기록 후보 추출 | 확정된 수행 기록 저장·이력 관리 |
| 개인화 후보의 자연어 설명 | 시간 오차·반복 패턴 등 통계 계산 |
| 리포트 서술과 대화형 코칭 | 리포트의 근거 수치·그래프 데이터 제공 |
| 필요한 UI 유형 제안 | 승인 상태·스키마 검증 후 렌더링·실행 |

## UI 데이터 계약

AI가 React 코드나 HTML을 자유 생성하지 않는다. AI는 필요한 UI 유형과 구조화된 정보를 전달하고, 프론트는 미리 구현된 컴포넌트를 렌더링한다. 저장된 목표·작업·재계획 카드는 `goal_id`, `task_id`, `proposal_id` 같은 ID로 **서버가 검증한 데이터를 조회**한다. 대화형 온보딩 변경안의 미확정 학기·목표 카드는 아직 업무 데이터 ID가 없으므로 검증된 표시용 payload와 `draft_id`를 `ref`에 담는다. `Message.ui_blocks`에 저장하고 최신 확정 가능 여부는 `GET /conversations/{id}/drafts/{draft_id}`로 확인한다. 확정 요청은 원본 payload를 다시 제출하지 않는다. 채팅·카드·로드맵이 모두 같은 데이터를 참조한다.

| 컴포넌트 | 용도 | 표시 조건 |
|---|---|---|
| `ChatPanel` | 지속되는 AI 대화 | 항상 |
| `SemesterCard` (신규 변경안) | 학기 이름·날짜 확인·수정·확정 | 학기 정보 확인 필요 시 |
| `GoalCard` | 목표 확인·수정. 변경안: 목표·마일스톤·주간 작업 초안과 확정 상태 표시 | 목표 설정 중 또는 확정 후 |
| `RoadmapView` | 전체 로드맵 | 탭 진입 또는 요청 |
| `WeeklyTaskWidget` | 이번 주 할 일 | 메인 토글 |
| `TaskCard` | 작업 정보·실행 상태 | 작업 확인 필요 |
| `ReplanCard` | 추천안·영향·승인 | 재계획 시 |
| `MemoryPanel` | 개인 기억 확인·수정·끄기·삭제 | 기억 조회·수정, 설정 |
| `ReviewPanel` | 대화형 회고 + 리포트 | 회고 시 |
| `CalendarView` | 주간/월간 시간 배치 | 일정 요청 시 |
| `SquirrelWidget` | 다람쥐 캐릭터(끌 수 있음) | 설정에 따라 |

## 인증

- 로그인은 Supabase 인증을 사용한다. 프론트가 받은 JWT를 `Authorization: Bearer <token>`으로 보내고, FastAPI의 `deps.get_current_user_id`가 검증해 `user_id`를 돌려준다.
  - 검증 항목: 서명(토큰 헤더의 `alg`가 HS256이면 `SUPABASE_JWT_SECRET`, ES256·RS256이면 JWKS), `exp`, `aud = authenticated`, `iss = {SUPABASE_URL}/auth/v1`, `sub`(UUID). 하나라도 실패하면 `401`.
  - 인증에 성공한 사용자의 `User` 행이 없으면 첫 요청에서 만든다(`user_service.ensure_user`).
- 모든 서비스 함수는 `user_id`를 인자로 받고, 소유권을 검사한다. 다른 사용자 데이터는 404.
- 대화형 온보딩 변경안에서도 `conversation_id`, `draft_id`, 학기와 목표의 소유권을 서버가 검증한다. 새 테이블에도 기존 RLS 원칙을 적용하고 클라이언트/LLM이 넘긴 사용자 ID나 확정 상태를 신뢰하지 않는다.
- 외부 캘린더 등 외부 서비스 변경은 연결 권한과 변경별 확인이 필요하다.

## 환경변수 (`apps/api/.env.example`)

| 키 | 설명 | 상태 |
|---|---|---|
| `DATABASE_URL` | 기본 `sqlite:///./aimo.db`. 운영은 Supabase `postgresql://...` (직접 연결이 안 되면 Session pooler 주소) | 확정 |
| `CORS_ORIGINS` | 기본 `*`. 배포 시 Vercel 도메인으로 제한 (쉼표 구분) | 확정 |
| `ENABLE_DEV_ROUTES` | `/dev/*` 활성화. **운영에서는 반드시 `false`** | 확정 |
| `PLANNING_BUFFER_PERCENT` | 주간 부하 계산 여유 비율(%). 배정 한도 = `floor(가용 분 × (1 − 비율/100))`. 기본 `20` | 확정 |
| `SUPABASE_URL` | Supabase 프로젝트 주소(`https://<ref>.supabase.co`). 비대칭 서명 키(ES256·RS256) 토큰의 공개 키를 `/auth/v1/.well-known/jwks.json`에서 조회하고, 발급자(`iss`)를 검증한다 | 확정 |
| `SUPABASE_JWT_SECRET` | 레거시 공유 시크릿(HS256)으로 서명한 토큰 검증용. 프로젝트가 비대칭 서명 키만 쓰면 비워 둔다 | 확정 |
| `OPENAI_API_KEY` | 학교 제공 BAZE API 인증키. 서버 환경 변수로 관리하며 Git에 커밋하지 않는다. | 반영 |
| `OPENAI_BASE_URL` | BAZE API Gateway 주소 (`https://api.baze.co/v1/gateway`) | 반영 |
| `OPENAI_MODEL` | 호출할 AI 모델 ID. 초기 연결 테스트는 `gpt-5.2` 사용 | 반영 (최종 모델 미확정) |
| `AI_MODE` | AI 실행 모드 (`mock`, `real`). 미설정 또는 빈 값일 경우 `mock`을 사용하며, `real` 설정 시에만 실제 API를 호출한다. 그 외 값은 오류로 처리한다. | 반영 |

### AI 실행 모드

- `mock`: 실제 AI API를 호출하지 않고 테스트용 응답을 반환한다.
- `real`: 학교 제공 BAZE API를 호출하여 실제 AI 응답을 반환한다.
- 개발 및 테스트 중 불필요한 API 호출과 크레딧 소모를 방지하기 위해 기본값은 `mock`으로 설정한다.
- AI 설정은 `app/config.py`의 Settings에서 공통으로 관리한다.
- 기본 텍스트 생성은 `llm_provider.py`, Chat Agent 구성은 `chat_runtime.py`를 통해 수행한다.
- Chat API는 `mock`과 `real` 모드 모두 Real Tool Registry를 사용하므로 실제 서비스 데이터를 조회할 수 있다.
- Mock Registry는 AI 단독 개발 및 단위 테스트에 사용한다.
- MockChatLLM의 도구 선택은 정해진 테스트 문장을 기반으로 하며 실제 자연어 이해를 수행하지 않는다.
- 대화형 온보딩 변경안에서는 mock/real 모두 같은 `ChatRequest.action`, `semester_card`, `goal_card`, 상태 전이와 B1 검증 계약을 사용한다. Mock은 결정적인 테스트용 초안을 생성하고 실제 LLM 호출 없이 검증한다. 실제 서비스에 저장하지 않은 경우 `saved`나 실제 ID를 가장하지 않는다.
- 자동화 테스트에서는 실제 외부 LLM 호출을 Mock 처리한다.


## 배포

- web: Vercel / api: Render / DB·인증: Supabase (프론트·백엔드·DB 분리 배포)
- Render 기준: 저장소 루트의 `render.yaml`(Blueprint)을 쓴다. Root `apps/api`, Build `pip install -r requirements.txt`, Start `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`(시작할 때마다 마이그레이션 적용), Health Check `/health`, Python 3.13
- `render.yaml`은 `ENABLE_DEV_ROUTES=false`, `PLANNING_BUFFER_PERCENT=20`을 고정하고, 시크릿·환경별 값(`DATABASE_URL`, `CORS_ORIGINS`, `SUPABASE_*`, `OPENAI_*`, `AI_MODE`)은 `sync: false`로 두어 Render 대시보드에서 입력한다.
- `DATABASE_URL`은 Supabase 대시보드의 연결 주소를 그대로 넣는다(`postgresql://…`). 서버가 드라이버(`postgresql+psycopg`)를 붙인다. Render는 IPv4 전용이므로 Session pooler(5432) 주소를 쓴다(S-03 12번).
- 모든 테이블은 RLS를 켜고 정책을 두지 않는다. Supabase REST(anon·authenticated 키)로는 테이블에 접근할 수 없고, 데이터는 백엔드 API로만 읽고 쓴다. 프론트는 Supabase를 로그인에만 쓴다.
- 배포 전 체크: 환경변수, `CORS_ORIGINS`를 Vercel 도메인으로 제한, `/dev/*` 비활성(`ENABLE_DEV_ROUTES=false`). 다른 사용자 데이터 격리는 `tests/test_isolation.py`가 ID가 들어가는 모든 경로를 검사한다.

## 운영 요건

실제 사용자를 대상으로 하려면 다음을 갖춘다.

- AI 요청별 응답 지연·토큰 사용량·비용 기록, 모델별 비용·품질 비교 테스트
- 도구 호출 실패 및 재시도 정책, 사용자별 API 요청 한도
- DB 백업과 마이그레이션 절차
- 개인정보 삭제 및 기억 비활성화 처리
- 에러 모니터링, **승인된 계획 변경의 성공·실패 이력 조회**
- 대화형 온보딩 도입 시 상태 버전 충돌·중복 확정·시작 요청 재시도와 저장 결과 복구를 검증한다. 로그에는 인증 토큰이나 대화의 불필요한 개인정보를 남기지 않는다.
