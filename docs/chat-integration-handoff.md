# 채팅 통합 연동 안내 (2-10a, 팀 검토용)

## 활성화와 적용 순서

- 기존 개별 `ENABLE_GOAL_CHAT`, `ENABLE_SEMESTER_ONBOARDING`, `ENABLE_TASK_CHAT`, `ENABLE_REPLAN_CHAT`, `ENABLE_ONBOARDING_FOLLOWUP`, `ENABLE_MEMORY_CHAT`, `ENABLE_REVIEW_CHAT`의 기본값은 false다.
- `ENABLE_INTEGRATED_CHAT=true`는 일곱 설정을 한꺼번에 true로 만든다. 개별 값을 false로 명시해도 통합 옵션이 우선한다. 기본값은 false이며 기존 동작은 변경하지 않는다.
- 신규 통합 테스트는 격리된 테스트 DB와 설정 오버라이드로 동작한다. 테스트 실행 전에 `.env`를 바꾸지 않는다. 운영 DB/실제 사용자 계정에 적용하지 않는다.
- 통합 기능은 이전 2-3, 2-9a의 DB 마이그레이션을 요구한다. B1과 현재 Alembic head, RLS 및 배포 순서를 협의한 뒤 적용한다. 이번 패치 자체는 신규 마이그레이션이 없다.
- Mock은 명시된 필드 입력용이다. Real의 실제 Baze 모델/API 호출, 비용, 응답 품질 및 예외는 별도 테스트가 필요하다.

## 프론트(F) 연동 계약

현재 기준 `apps/web/lib/api/chat.ts`는 POST /chat만 호출하며, `hooks/useChat.ts`는 로컬 TanStack Query 캐시에서 대화를 관리한다. `types/api.ts`의 기존 `goal_card`는 goal_id 참조 형태다. 프론트는 다음 계약을 별도 PR로 반영한다.

1. POST /chat/start: `{ "request_id": "<UUID>", "conversation_id": null }`. 기존 대화에서는 conversation_id를 전달한다. 재시도할 때 같은 request_id를 재사용한다. 반환은 `{conversation_id, assistant_message: ChatResponse | null}`. 서버가 반환한 메시지는 message_id로 중복 제거한다. 기존 학기 입력 화면은 채팅 수집 흐름과 중복되지 않게 변경한다.
2. POST /chat: 기존 `{conversation_id, message}`에 선택적 `action`을 추가한다. `confirm_semester_draft`, `confirm_goal_draft`, `revise_goal_draft`, `revise_semester_draft`, `reject_onboarding_draft`는 `draft_id` 필요. 학기 수정만 `changes` 객체를 추가한다. 확정 요청에 목표/학기 전체 payload를 보내지 않는다. `message`는 비어 있으면 안 된다.
3. `semester_card.ref` 및 `goal_card.ref`의 `draft_id` 기반 pending/saved/rejected 표현 추가. 기존 `goal_card.ref.goal_id`와 구분한다. goal_card pending은 `confirmable`과 `confirmation_requirements`, 주차별 `weekly_load`, `goals`를 표시한다. saved는 `goal_ids`, semester saved는 `semester_id`를 사용한다. roadmap/task/replan의 기존 ID 계약 유지.
4. GET /conversations/{id}/messages: 과거 메시지의 ui_blocks 렌더링. GET /conversations/{id}/drafts/{draft_id}: `{draft_id,kind,status,result}`로 최신 저장 생명주기 조회. `pending`이고 goal의 `confirmable`이 true일 때에만 확정 버튼을 활성화한다. 조회 실패, saved/rejected/superseded 시 버튼 비활성화. 409는 상태 및 최신 카드 재조회, 404는 접근 불가로 처리한다. 외부 계획 변경으로 아직 pending인 카드도 확정 시 409가 될 수 있다. 저장 성공 후 관련 학기, 목표, 로드맵, 작업, 부하, 보상 쿼리 무효화.
5. `task_card` 내 기존 보상 UI는 실제 /rewards의 cause_event_id/지급 내역을 활용한다. `replan_card`는 기존 /proposals API 승인·거절·되돌리기를 그대로 사용한다.

## B1 및 최종 검증

- 현재 초안 상태는 Conversation.agent_state의 활성 초안/확정 영수증, 저장된 카드 메시지에서 확인한다. 거절은 상태 및 메시지를 함께 저장한다. 별도 OnboardingDraft 테이블을 구현한 것은 아니다. 조회는 해당 대화의 메시지 전체를 역순 탐색하므로 긴 대화의 비용과 삭제 정책에 제약이 있다. 별도 테이블/인덱스/마이그레이션, 과거 데이터 이관 여부, 독립적인 생명주기 원장은 다음 검토 사항이다.
- 가용 시간이 명확하면 기록하고, 재계획 변경은 승인 후 적용한다. 수집한 목표 필드와 실행/재계획 표현의 충돌을 줄이기 위해 명시적인 필드 접두사를 우선한다. 복합 자연어 발화의 완전한 의도 해석은 미구현이다.
- 실제 PostgreSQL 동시 요청과 RLS, 실제 LLM, 프론트 화면, 기억·개인화·회고, 운영 배포는 이 패치의 완료 범위가 아니다.
- 로컬: `python -m pytest tests/agents/test_integrated_chat_settings.py tests/test_integrated_chat.py -v`, 이후 `python -m pytest tests/ -v`. 테스트의 실제 DB는 임시 SQLite다.

## 2-10b — 독립 온보딩 초안 원장 (B1 검토 필요)

- 신규 테이블 `onboarding_drafts`, Alembic revision `c8f4e2219a70` (직전 `b9f41d207ce3`). PostgreSQL RLS 활성화 및 SQLite/PostgreSQL 부분 유니크 인덱스로 대화별 pending 최대 1개를 강제한다.
- `GET /conversations/{conversation_id}/drafts/{draft_id}` 및 기존 action 형식은 변경하지 않는다. 상태 조회와 저장 재시도는 원장을 기준으로 처리한다. 확정 원본은 원장의 `payload`를 사용하고 수집 캐시와 불일치하면 409로 차단한다. 기존 대화 JSON의 초안/영수증 필드는 호환용으로 유지한다.
- 상태 변경, 확정된 도메인 데이터, 메시지와 원장 기록은 같은 트랜잭션에서 저장한다. 이전 초안은 새 카드 발급 시 superseded로 닫으며 학기/목표를 포함해 pending은 동시에 한 개만 허용한다. 대화 삭제 시 원장과 메시지는 삭제하되 학기/목표/작업 등 확정 데이터는 유지한다.
- 기존 데이터 이전: 과거 카드의 상태·결과·메시지 참조를 복원하고 현재 pending만 원본 수집 JSON을 보존한다. 과거에 원본 계획 스냅샷이 없으면 표시용 payload만 보관하고 스냅샷/버전을 추정하지 않는다. 기존 복수 pending은 마지막으로 표시한 카드 하나만 유지한다. 확정 영수증이 일치하지 않으면 이전을 중단한다. 이전에 닫힌 카드의 실제 종료 시각을 복원할 수 없으면 null로 둔다. 목표 스냅샷의 학기 이름은 기존 계약에 없으므로 ID/기간만 저장한다.
- 운영 적용 전: B1과 migration head 및 데이터 이전 정책 합의, 백업, 별도 PostgreSQL 환경에서 upgrade 및 동시 확정/권한 검사. 이 마이그레이션은 기존 데이터 조회가 필요하므로 오프라인 SQL 생성 모드가 아닌 온라인 마이그레이션을 사용한다. 다운그레이드는 원장 테이블을 삭제하지만 이전 단계와 호환되는 JSON/메시지는 유지한다. 이미 정리된 복수 pending을 자동 복구하지 않는다.

## 2-10c — 실제 AI 활성화 전 검증 (2026-12-15, 팀 검토용)

이 절과 2-10b가 앞 절의 임시 초안 저장 설명 및 마이그레이션 목록보다 우선한다. 운영 기본값/프론트 코드/API 계약은 변경하지 않는다.

### 1. 로컬 검증 (운영 DB 연결 불필요)

`apps/api`에서 가상환경을 활성화한 뒤:

```bash
python -m pytest tests/agents/test_integrated_smoke_check.py -v
python -m pytest tests/ -v
python scripts/check_integrated_chat.py --mode mock
```

이 스크립트는 별도 프로세스에서 임시 SQLite 파일, 임시 인증용 HS256 키, 가상 사용자로 앱을 실행하고 실제 Alembic `head`까지 적용한다. 서버 포트를 열지 않고 ASGI로 실제 라우터를 호출한다. `.env` 파일을 수정하지 않으며 기존 DB URL, Supabase 인증 설정, Dev 라우트 활성화 설정을 임시 환경 변수로 덮어쓴다. Mock 모드는 외부 모델 호출을 차단한다. DB는 종료 후 임시 디렉터리와 함께 삭제된다. 실제 서비스 계정이나 데이터를 넣지 않는다.

검증 항목: 최초 질문 중복 방지, 학기 카드의 승인 전 미저장, 다른 사용자 초안 접근 차단, 학기/목표 확정 재시도, 주차별 가용 시간, 목표와 마일스톤·작업 생성, 재계획 승인 전 미변경, 거절 시 가용 시간 유지, 명시적 보류 승인 및 되돌리기, 부분 완료와 완료, 보상 원인 이벤트, 중복 지급 방지, 목표 완료 및 후속 질문. 다음 학기 생성/이전 기록 보존은 기존 `tests/test_integrated_chat.py`에서 고정 시계로 검증한다. 실행 중 KST 날짜가 넘어가면 다시 실행한다.

### 2. Real 모드 검증 (외부 API 호출 발생)

기존 `apps/api/.env` 또는 환경 변수에 학교에서 제공받은 실제 `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`이 설정되어 있어야 한다. 키나 DB URL을 커밋하거나 공유하지 않는다. 기존 `.env`의 AI_MODE와 통합 플래그를 바꿀 필요 없이 다음 명령만 실행한다.

```bash
python scripts/check_integrated_chat.py --mode real --max-calls 30
```

명시적으로 `--mode real`을 지정한 경우에만 설정된 외부 API에 가상의 학기·목표·작업 데이터를 전송한다. 현재 SDK 어댑터는 요청마다 클라이언트를 한 번 생성하고 SDK 재시도를 사용하지 않으므로 클라이언트 생성 시도 수를 30회로 제한한다. 비용 제한을 금액으로 보장하는 것은 아니다. 결과가 달라질 수 있으며, 모델이 확정 가능한 초안이나 유효한 조정안을 반환하지 않으면 스크립트는 실패로 종료한다. 응답 내용/실패 지점을 검토한 후 재시도한다. 성공 결과는 특정 합성 시나리오 검증일 뿐, 모든 자연어 입력의 품질을 증명하지 않는다. 이 스크립트는 실제 PostgreSQL, Supabase JWKS, 브라우저/프론트 렌더링을 검증하지 않는다.

### 3. 공동 통합 및 배포 게이트

B1: 최신 main과 병합 충돌 점검, 서비스 변경 및 3개 migration (`ae12b6f904d1`, `b9f41d207ce3`, `c8f4e2219a70`) 검토, 기존 데이터 백업, 별도 PostgreSQL 검증 환경에서 Alembic head 및 데이터 이전·동시 확정·RLS 검사. 실제 프로젝트 DB에는 팀 합의 전 migration을 적용하지 않는다. 배포 환경의 `ENABLE_DEV_ROUTES=false` 유지.

F: 위 API 계약을 현재 프론트 코드에 연결하고 학기 설정 화면과 채팅 시작 중복 제거, 초안 상태에 따른 버튼 제어, 저장 후 쿼리 무효화, 카드 실패·409/404·새로고침 시 상태 확인, 목표/로드맵/작업/보상/재계획 UI 실제 렌더링을 검증한다. 별도 개발 DB와 테스트 사용자 사용.

B2: Mock 및 Real 스크립트 실행 결과를 비교하고 자연어 표현·모델 오류 케이스를 추가 평가한다. 현재 명시적 작업/목표 완료·재계획 의도는 제한된 규칙 기반이고, Real Adjuster는 미착수 작업의 보류 후보만 선택한다. 자유 복합 발화, 자동 주차 재배치, 기억·개인화·회고의 전체 채팅 통합은 이번 작업의 완료 범위가 아니다.

공동 확인: 마이그레이션과 프론트 연동을 마친 별도 개발/스테이징 환경에서만 `ENABLE_INTEGRATED_CHAT=true` 및 원하는 `AI_MODE=mock` 또는 `real`로 서버를 재시작한다. 기존 개별 설정과 통합 설정의 우선순위에 주의한다. 실제 E2E 검증 전 운영 기본값을 true로 변경하지 않는다. 배포 전 인증·RLS·롤백 계획, 비밀값 제외 및 비용/오류 로그 점검이 필요하다.

PR 준비: 작업을 별도 브랜치에 정리하고 `git status --short`, `git diff --stat`, `git diff --check`로 검토한다. `git add`는 검토한 파일만 지정한다. `.env`, `.venv`, 로컬 DB, 테스트 사용자 토큰 및 API 키는 제외한다. 테스트 결과에는 실제 실행한 Mock/Real 여부와 미검증 영역을 함께 기재한다.

## B2-07 — Learner 추가 연동

- 통합 옵션이 기억 채팅 경로도 켠다. 기억 CRUD API와 스키마는 유지한다. 저장된 지원 형식의 활성 기억은 Planner/Adjuster의 최신 추천 입력에 반영한다.
- `memory_panel`은 기존 설정의 기억 관리 컴포넌트를 재사용한다. 채팅 전용 턴은 일반 LLM의 최근 대화 이력에서 제외한다.
- 테스트: `python -m pytest tests/agents/test_learner.py tests/test_memory_chat.py tests/test_memories_api.py -v` 후 전체 pytest 및 mock smoke. 실제 LLM의 개인화 품질과 운영 DB·웹 연동은 별도 검증한다.

## B2-08 — Reflector 추가 연동

- 통합 옵션은 기억과 회고 채팅 경로까지 켠다. 기존 회고 생성 API 역시 같은 옵트인 Reflector 경로를 사용한다. GET 및 DB 스키마는 그대로다.
- LLM은 근거·다음 행동 후보 ID만 추천하고 서버가 문장을 조합한다. 오류는 근거 기반 기본 문장으로 대체한다. 실제 기록과 보상은 B1 서비스가 관리한다.
- `python -m pytest tests/agents/test_reflector.py tests/test_reflector_chat.py tests/test_reviews_api.py tests/test_semester_review_api.py -v` 후 전체 pytest, mock smoke 및 프론트 타입/빌드 검증. Real 추천 품질과 운영 환경은 별도 검증.

## QA-03 — 반복 평가 및 오류 대응

- `docs/qa-03-ai-evaluation.md`에 공식 평가 항목별 근거, 미검증 항목, 실행 방법을 정리했다.
- 기존 smoke를 유지하며 `scripts/evaluate_ai.py`에서 확장 시나리오를 별도 프로세스와 임시 DB로 반복한다. Real은 명시적으로 선택하고 전체 호출 수를 제한한다. 토큰/지연 시간은 응답 메타데이터만 기록한다. 실제 요율과 usage가 없으면 비용은 추정하지 않는다.
- 이전 문서의 미연동 설명은 각 B2-03~08 연동 이후 현재 코드와 맞춰 읽는다. 실제 배포 활성화 여부는 팀 검증 후 결정한다.

## AI 통합 피드백 반영

- 통합 설정(`ENABLE_INTEGRATED_CHAT=true`)에서 학기 날짜 추정, 학기 종료일 기준 목표 기한, 주차별 가용 시간 질문 및 자동 계획 재개를 지원한다. 확정되지 않은 주차와 0분을 구분하며 기존 목표·계획 승인 계약은 유지한다.
- 학기 회고 화면의 버튼은 선택한 학기 ID를 전달한다. 학기 이름도 지원하며 이름 중복 시 ID를 확인한다. 기존 학기 집계의 읽기 전용 요약이며 별도 회고 레코드나 보상을 생성하지 않는다. 주간 narrative 저장과 기억 서비스는 기존 연동을 재사용한다.
- 새 DB 마이그레이션 없음. 앞선 PR들의 기존 마이그레이션 적용 및 배포 환경 플래그는 서비스 백엔드 담당자와 확인한다.
- `python -m pytest tests/agents/test_onboarding_feedback.py tests/agents/test_semester_setting.py tests/test_integration_feedback.py tests/test_integrated_chat.py -v` 후 전체 pytest, 기존 mock smoke, 확장 Mock/Real 평가 및 프론트 타입 검사/빌드를 진행한다.


### 배포 피드백 추가: 학기 날짜 및 가용 시간 입력

- 연·월·일이 명확한 학기 기간(예: `겨울방학 2026-12-28일부터 2027-2-28일까지`)은 서버에서 직접 해석하고 학기 카드를 생성한다. 한 자리 월·일도 지원하며 카드 확정 전 DB에 저장하지 않는다.
- 목표별 `weekly_available_minutes`는 선택 참고 정보다. 통합 채팅에서 목표·완료 기준·기한 수집을 완료하면 실제 주차별 DB 가용 시간 확인으로 이동한다. 기존 목표별 시간 질문에 입력한 답은 목표 참고값으로만 반영하며 전체 주차 가용 시간을 변경하지 않는다.
- 주차가 명시된 확인 질문에는 `40시간`, `주 40시간`, `8시간 30분`, `평일 하루 5시간, 주말 하루 8시간` 등을 지원한다. 평일·주말의 하루 기준/합계가 불명확하면 재확인하며, 목표별 시간은 전체 주차 시간으로 기록하지 않는다. 제안값이 있으면 `설정대로`로 그 주만 확정할 수 있다.
- 설정에 표시되는 합계는 해당 **주차의 제안값**일 수도 있다. 계획 범위의 각 주가 확인된 경우에만 확정 가능한 계획 카드를 만든다. 현재 주와 미래 학기 첫 주의 값은 별개이며, 이미 확정된 주는 반복 질문하지 않는다. 미래 주차의 시간 확인과 목표·계획 카드 확정은 별개다.
- 운영 Render의 `ENABLE_INTEGRATED_CHAT=true`, `AI_MODE=real`과 실제 서버의 AI 키·모델 설정을 확인한다. 기존 `render.yaml`에는 통합 플래그가 명시되어 있지 않으므로 환경변수는 배포 담당자가 점검한다. Vercel은 `NEXT_PUBLIC_API_MOCK=false`, `NEXT_PUBLIC_API_URL`(실제 API 주소), Supabase 공개 인증 설정을 확인한다. 이 수정에 새 마이그레이션은 없다. 기존 Alembic head 적용과 실제 사이트 재검증은 필요하다.
