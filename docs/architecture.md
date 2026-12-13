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

AI가 React 코드나 HTML을 자유 생성하지 않는다. AI는 필요한 UI 유형과 구조화된 정보를 전달하고, 프론트는 미리 구현된 컴포넌트를 렌더링한다. 카드는 `proposal_id` 같은 ID로 **서버가 검증한 데이터를 조회**한다. 채팅·카드·로드맵이 모두 같은 데이터를 참조한다.

| 컴포넌트 | 용도 | 표시 조건 |
|---|---|---|
| `ChatPanel` | 지속되는 AI 대화 | 항상 |
| `GoalCard` | 목표 확인·수정 | 목표 설정 중 |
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


### AI 실행 모드

- `mock`: 실제 AI API를 호출하지 않고 테스트용 응답을 반환한다.
- `real`: 학교 제공 BAZE API를 호출하여 실제 AI 응답을 반환한다.
- 개발 및 테스트 중 불필요한 API 호출과 크레딧 소모를 방지하기 위해 기본값은 `mock`으로 설정한다.
- AI 설정은 `app/config.py`의 Settings에서 공통으로 관리한다.
- 기본 텍스트 생성은 `llm_provider.py`, Chat Agent 구성은 `chat_runtime.py`를 통해 수행한다.
- Chat API는 `mock`과 `real` 모드 모두 Real Tool Registry를 사용하므로 실제 서비스 데이터를 조회할 수 있다.
- Mock Registry는 AI 단독 개발 및 단위 테스트에 사용한다.
- MockChatLLM의 도구 선택은 정해진 테스트 문장을 기반으로 하며 실제 자연어 이해를 수행하지 않는다.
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
