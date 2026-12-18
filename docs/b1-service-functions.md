# B1 서비스 함수 목록 (B2 도구용)

B2(AI 백엔드)의 도구는 이 문서의 `app/services/` 함수를 감싼 얇은 래퍼다. **B2는 DB를 직접 조회·수정하지 않는다.** HTTP 계약과 동작 규칙은 `docs/api-spec.md`가 기준이고, 이 문서는 같은 동작을 Python 함수로 부르는 방법만 정리한다.

> **대화형 온보딩 변경안:** 아래 기존 함수는 최신 공유 코드 기준이며, `신규 계약` 또는 `확장 계약`으로 표시한 함수·인자·스키마는 아직 구현된 것이 아니다. `domain-design.md`, `data-model.md` 7.1~7.3, `api-spec.md`의 대화형 온보딩 계약, `architecture.md`와 함께 F·B1·B2 합의 후 구현한다.

## 공통 규칙

- **인자:** 모든 함수는 `(db: AsyncSession, user_id: str, ...)`를 받는다. `user_id`는 `/chat` 요청의 인증 사용자(`deps.CurrentUserId`)다. LLM이 만든 값이나 요청 본문의 사용자 ID를 넣지 않는다.
- **세션:** 라우터에서 받은 `db`(`Depends(get_db)`)를 그대로 넘긴다. 함수마다 안에서 `async with db.begin()`으로 트랜잭션을 열고 닫는다. 그래서 다음을 지킨다.
  - 같은 세션으로 여러 함수를 **차례로** 불러도 된다.
  - 함수 호출 사이에 `db.execute()` 같은 직접 쿼리를 하지 않는다. 트랜잭션이 자동으로 열려 다음 함수의 `db.begin()`이 실패한다.
  - **AI 응답을 기다리는 동안 트랜잭션을 열어 두지 않는다**(S-03 12번). LLM 호출은 함수 호출 사이에 한다.
- **복합 저장(변경안):** 학기·목표의 온보딩 확정은 B1의 단일 공개 서비스가 트랜잭션을 소유한다. 기존 공개 함수(`create_goal`, `create_semester`, `update_semester`)를 열린 트랜잭션 안에서 다시 호출하지 않는다. 내부 저장·검증 헬퍼로 분리하여 재사용하고, 사용자/대화/초안 잠금 순서를 통일한다. AI 호출은 잠금·트랜잭션 밖에서 수행한다.
- **입력:** `app/schemas/`의 Pydantic 모델로 만든다. LLM 출력은 먼저 이 모델로 검증하고, `ValidationError`면 사용자에게 다시 묻는다.
- **반환:** ORM 객체 또는 응답 스키마다. 도구 결과로 LLM에 넘길 때는 `XxxOut.model_validate(obj).model_dump(mode="json")`로 바꾼다. 응답 스키마 이름은 각 행에 적었다.
- **오류:** `HTTPException` 하위 클래스를 던진다. 도구는 잡아서 실패로 돌려주고, 사용자에게 성공했다고 말하지 않는다.
  - `404` 없음 또는 다른 사용자 소유 · `409` 상태 충돌(이미 처리됨, 버전 불일치, 보관한 항목 등) · `422` 값 오류
  - 메시지(`exc.detail`)는 사용자에게 그대로 보여 줄 수 있는 한국어 문장이다.
- **수치:** 시간·진행률·부하·도토리·회고 수치는 함수 결과에서만 가져온다. LLM이 계산하거나 지어내지 않는다.

## 실행 구분

| 구분 | 뜻 | 예 |
|---|---|---|
| **조회** | 언제든 호출 | 작업 목록, 부하, 기억 |
| **즉시 기록** | 사용자가 분명하게 말하면 바로 저장하고 [실행 취소]를 보여 준다 | 실행 기록, 이번 주 가용 시간, 명시한 선호 |
| **확인 후** | 초안 또는 변경 대상과 영향을 보여 주고 사용자가 버튼 또는 명확한 자연어로 확정한 뒤 호출 | 새 목표 저장, 목표·마일스톤 의미 수정, 달성 확인, 작업 보관 |
| **온보딩 확정(변경안)** | 인증된 대화에서 명시적인 `ChatRequest.action`과 서버 `draft_id`를 검증한 후 B1이 실행 | 학기 생성·수정·재사용 확정, 목표·계획 일괄 저장. 자연어 확정만으로는 저장하지 않음 |
| **승인 필요** | 조정안을 만들고, 사용자가 승인해야 반영 | 작업 미루기·재배정·예상 시간 변경 |
| **B2 호출 금지** | 프론트 버튼 전용이거나 코드가 자동 처리 | 도토리 직접 지급, 작업 보관을 제외한 목표·마일스톤 보관, 프론트 전용 삭제 동작 |

## 함수 목록

### 사용자 · 학기 (`user_service`, `semester_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `semester_service.get_current_semester(db, user_id)` | — | `Semester` → `SemesterOut` | 조회 | 없으면 `404`. 목표 저장 전에 학기 설정을 안내할 때 |
| `semester_service.create_semester(db, user_id, SemesterCreate)` | `{name, start_date, end_date}` | `Semester` | 확인 후 | 기존 함수. 겹치면 `409`. 온보딩 확정에서는 아래 신규 계약을 사용 |
| `semester_service.update_semester(db, user_id, semester_id, SemesterUpdate)` | `{name?, start_date?, end_date?}` | `Semester` → `SemesterOut` | 확인 후 | 기존 구현 함수 추가 기재. 기간 축소로 범위를 벗어나는 작업/마일스톤이 있으면 영향 정보와 `409`, 날짜 역전 `422`. 온보딩 확정은 아래 신규 계약 사용 |

### 목표 · 로드맵 (`goal_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `create_goal(db, user_id, GoalCreate)` | 목표·마일스톤·가까운 1~2주 작업 | `Goal` → `GoalOut` | 확인 후 | 학기 없으면 `409`. 기존 단건 API 유지. 온보딩 카드 확정은 아래 신규 일괄 계약 사용 |
| `list_goals(db, user_id)` | — | `list[Goal]` | 조회 | 보관 제외 |
| `get_goal(db, user_id, goal_id)` | — | `Goal` | 조회 | |
| `get_roadmap(db, user_id, goal_id)` | — | `RoadmapOut` | 조회 | |
| `update_goal(db, user_id, goal_id, GoalUpdate)` | `{title?, description?, completion_criteria?}` | `Goal` | 확인 후 | 마감·우선순위는 받지 않음 |
| `add_milestone(db, user_id, goal_id, MilestoneCreate)` | `{title, month_index, completion_criteria}` | `Milestone` → `MilestoneOut` | 확인 후 | |
| `update_milestone(db, user_id, milestone_id, MilestoneUpdate)` | 보낸 필드만 | `Milestone` | 확인 후 | |
| `complete_milestone(db, user_id, milestone_id)` | — | `Milestone` | 확인 후 | 사용자가 결과물 완성을 확인했을 때. 도토리는 코드가 지급 |
| `complete_goal(db, user_id, goal_id)` | — | `Goal` | 확인 후 | 같음 |
| `goal_onboarding_service.get_snapshot(db, user_id, today, plan_start=None)` | 오늘(KST), 계획 시작일(선택) | `GoalPlanningSnapshot \| None` | 조회 | 목표 대화 계획 범위: 기준일 `max(오늘, 학기 시작일, plan_start)`의 주와 다음 주(최대 2주, 학기 종료 이후 주 제외). "1월 12일부터 시작" 같은 말을 `plan_start`로 넘긴다. 과거 날짜는 오늘로 맞춰지고, 학기 종료일 이후면 `409`. 현재 학기 없으면 `None`. 확정 재검증은 초안의 기준일을 유지한다(#123) |

### 작업 (`task_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `list_tasks(db, user_id, week_start=, unassigned=, task_status=)` | 키워드 인자 | `list[Task]` → `TaskOut` | 조회 | `week_start` 생략 시 이번 주 |
| `get_task(db, user_id, task_id)` | — | `Task` | 조회 | |
| `add_task(db, user_id, goal_id, TaskCreate)` | `{title, est_minutes, done_criteria, milestone_id?, week_start?}` | `Task` | 확인 후 | |
| `update_task(db, user_id, task_id, TaskUpdate)` | `{title?, done_criteria?}` | `Task` | 확인 후 | 예상 시간·주 배정은 조정안으로 |


### 작업 보관 (`archive_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `archive_task(db, user_id, task_id)` | — | `Task` → `TaskOut` | 확인 후 | 채팅 내 확정 버튼 또는 사용자의 명확한 자연어 승인 후 호출 |

- 작업 보관은 채팅 내 버튼과 자연어 대화를 모두 지원한다.
- 대상 작업이 불명확하거나 사용자의 보관 의사가 확실하지 않으면 확인 질문을 한다.
- 보관 대상과 영향을 사용자에게 안내하고, 버튼 또는 자연어로 확인받은 뒤 실행한다.
- B2는 인증된 사용자 ID와 확인된 작업 ID를 기존 `archive_service` 함수에 전달한다.
- `archived_at` 및 `archive_group_id`는 서비스 백엔드에서 관리하며 LLM이 직접 생성하지 않는다.
- 보관된 작업은 일반 작업 조회와 부하 계산에서 제외한다.
- 서비스 호출에 성공한 뒤에만 보관이 완료되었다고 응답한다.
- 현재 Chat API에 해당 도구가 연결된 것은 아니며, 후속 기능 연동에서 구현한다.


### 실행 기록 (`progress_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `record(db, user_id, task_id, ProgressIn)` | `{status, percent?, note?, reason?, actual_minutes?, performed_on?}` | `ProgressResult {task, event_id}` | 즉시 기록 | 대상·비율이 모호하면 먼저 묻는다. `partial`은 `percent` 1~99 필수. "어제 했어"면 `performed_on`에 어제 날짜(한국 기준) |
| `correct(db, user_id, task_id, event_id, CorrectionIn)` | 같은 필드(`performed_on` 제외) | `ProgressResult` | 즉시 기록 | 최신 기록만. 아니면 `409` |
| `undo(db, user_id, task_id, event_id)` | — | `ProgressResult` | 즉시 기록 | [실행 취소] |
| `list_events(db, user_id, task_id)` | — | `list[ProgressEvent]` → `ProgressEventOut` | 조회 | |

### 가용 시간 · 부하 (`planning_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `get_load(db, user_id, week_start)` | 월요일 날짜 | `LoadOut` | 조회 | 재계획 판단의 근거. `load_status`·`overload_minutes`·`over_available_minutes` |
| `set_availability(db, user_id, week_start, minutes, "chat")` | 분, 출처 `chat` | `AvailabilityOut` | 즉시 기록 | "이번 주 4시간밖에 못 써" → 240. 작업 재배치는 별도 조정안 |
| `undo_availability(db, user_id, week_start)` | — | `AvailabilityOut` | 즉시 기록 | [실행 취소] |

### 재계획 (`proposal_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `create_proposal(db, user_id, week_start, ProposalCreate)` | `{reason, changes:[{task_id, action, new_est_minutes?, week_start?}]}` | `ProposalOut` (`impact` 포함) | 조회처럼 바로 | 작업은 바뀌지 않는다(`pending`). 응답에 `replan_card` 블록과 `set_pending_proposal`. `impact` 수치를 그대로 설명 |
| `get_proposal(db, user_id, proposal_id)` | — | `ProposalOut` | 조회 | |
| `approve(db, user_id, proposal_id)` | — | `ProposalDecision` | 승인 필요 | 사용자가 대화로 "응, 그렇게 해줘"라고 했고, 대화의 `pending_proposal_id`가 이 조정안일 때만. 모호하면 다시 묻는다. 버전 충돌 `409`면 새 조정안 |
| `reject(db, user_id, proposal_id)` | — | `ProposalDecision` | 승인 필요 | 사용자가 거절했을 때 |
| `revert(db, user_id, proposal_id)` | — | `ProposalDecision` | 확인 후 | [재계획 되돌리기]. 이후 변경 있으면 `409` |

승인·거절 뒤에는 `conversation_service.set_pending_proposal(..., None)`으로 참조를 해제한다.

### 대화 (`conversation_service`)

| 함수 | 입력 | 반환 | 비고 |
|---|---|---|---|
| `start_conversation(db, user_id)` | — | `Conversation` | `/chat`의 `conversation_id`가 `null`일 때 |
| `get_conversation(db, user_id, conversation_id)` | — | `Conversation` | 요청한 대화의 소유권 확인(`404`). `pending_proposal_id` 확인용 |
| `add_message(db, user_id, conversation_id, MessageCreate)` | `{role: user·assistant, content, ui_blocks}` | `Message` | 사용자 발화와 AI 응답을 각각 저장. AI 응답의 `message_id`를 `/chat` 응답에 넣는다. `ui_blocks.type`은 기존 7개 + 신규 `semester_card`(확장 계약). 기존 `goal_card`의 ref 변형도 지원 |
| `save_chat_turn(db, user_id, conversation_id, *, user_content, assistant_content)` | 사용자·AI 텍스트 | `Message` | 기존 구현은 두 메시지를 한 트랜잭션으로 저장하되 UI 블록은 빈 배열. 아래 확장 계약 참고 |
| `list_messages(db, user_id, conversation_id, limit=N)` | — | `list[Message]` | 맥락용 최근 N개(오래된 순) |
| `set_pending_proposal(db, user_id, conversation_id, proposal_id \| None)` | — | `Conversation` | 확인 중인 조정안 지정·해제 |

### 기억 (`memory_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `create_memory(db, user_id, MemoryCreate)` | `{kind, content, scope?, source, evidence, sample_size?}` | `Memory` → `MemoryOut` | 즉시 기록 | 사용자가 **명시한** 선호만 `kind="stated"`. 저장 결과를 알리고 [실행 취소](`delete_memory`). "오늘 피곤해" 같은 그날 맥락은 저장하지 않는다. `evidence`에 `{"message_id"}` |
| `list_usable_memories(db, user_id)` | — | `list[Memory]` | 조회 | 추천에 쓸 기억(켜져 있고, 추론 기억은 확인된 것만) |
| `delete_memory(db, user_id, memory_id)` | — | — | 즉시 기록 | 방금 저장한 기억의 [실행 취소] |

`kind="inferred"`(추론 기억)는 기준이 아직 정해지지 않아(`docs/open-decisions.md` 6번) 만들지 않는다.

### 회고 (`review_service`)

| 함수 | 입력 | 반환 | 비고 |
|---|---|---|---|
| `create_weekly_review(db, user_id, week_start)` | 월요일 날짜 | `(ReviewOut, created: bool)` | 수치·근거는 코드가 계산. 같은 주는 기존 회고 |
| `get_weekly_review(db, user_id, week_start)` | — | `ReviewOut` | 없으면 `404` |
| `set_narrative(db, user_id, review_id, NarrativeIn)` | `{narrative}` | `ReviewOut` | `metrics`·`references`만 근거로 쓴 문장. 없는 수치·심리 진단 금지 |

### 보상 (`reward_service`)

| 함수 | 비고 |
|---|---|
| `get_rewards(db, user_id)` → `RewardsOut` | 조회만. "도토리 몇 개야?"에 답할 때 |
| `on_task_status_change`, `grant_achievement` | **B2 호출 금지.** 실행 기록·달성 확인·회고 함수 안에서 코드가 지급한다 |
| `feed` | **B2 호출 금지.** 다람쥐 먹이주기 버튼(`POST /rewards/feed`) 전용. "다람쥐한테 도토리 줘"라고 하면 버튼을 안내한다 |

## 대화형 온보딩 서비스 계약 (신규·확장 설계안)

기존 공개 서비스의 HTTP 계약과 나머지 기능의 승인 정책은 그대로 유지한다. B2는 자연어를 구조화하고 카드·응답을 생성하며, B1은 인증 사용자에 대한 조회·검증·영속 저장을 맡는다. 다음 이름과 반환 타입은 구현 전 합의용 제안이며 현재 import 가능한 함수가 아니다(기존 함수 확장 표시 제외). 서비스 모듈명도 제안이다.

### 1. 맥락 조회 및 부하 검증

| 함수(제안) | 입력 | 반환(제안) | 구분 |
|---|---|---|---|
| `onboarding_service.get_context(db, user_id, conversation_id=None)` | 인증 사용자, 선택된 대화 ID 또는 `None` | `OnboardingContextOut`: 현재 학기(없으면 `None`), 기존 학기/목표 재확인 후보, 진행 목표, `plan_version`, 대화 상태 참조 | 조회, 신규 |
| `onboarding_service.preview_goal_load(db, user_id, semester_id, goals)` | 실제 학기 ID, 검증된 `list[GoalCreate]` | `GoalLoadPreviewOut`: 주차별 `LoadFigures`, 가용 시간 출처·확정 여부, 검증 기준 학기 스냅샷·계획 버전 | 조회, 신규 |

- 기존 `semester_service.get_current_semester`는 학기 없으면 `404`를 반환하므로 일반적인 신규 사용자 상태로 분기한다. 현재 학기 선정은 기존 규칙(한국 날짜 기준 종료일이 오늘 이후 또는 오늘인 학기 중 시작일이 가장 빠른 것)을 유지한다. 미래 학기의 계획 기준일은 `max(오늘, start_date)`로 맞춘다(변경안).
- `preview_goal_load`는 기존 `planning_service`의 `remaining_minutes`, `compute_load` 등 내부 계산 규칙을 재사용한다. 기존 작업의 잔여 분과 새 목표 전체의 배정 작업을 같은 `week_start`로 합산한다. 각 작업의 `milestone_index`는 그 목표의 배열을 참조한다. 기간과 겹치지 않는 주, 잘못된 날짜/참조는 검증 실패다. 미배정 작업은 주간 부하에서 제외한다.
- 가용 시간 미입력은 `null`/검증 불가로, 제안값은 미확정으로 구분한다. 기존 여유 시간·부하 상태 규칙을 유지한다. 초과 부하는 그대로 표시하고 조정안을 제시하며, 확정 허용 기준은 기존 정책 및 API 계약에 따른다. 임의로 여유 시간이나 가용 시간을 만들지 않는다.
- 사용자가 명확히 보고한 해당 주차의 가용 시간은 기존 `planning_service.set_availability(db, user_id, week_start, minutes, "chat")`으로 즉시 기록한다. 모호한 주차는 질문한다. 기존 지난주 확정값/기본 패턴의 미확정 제안 정책은 유지한다. 초안 취소와 별개이며, 작업 재배치는 별도 승인이다. 가용 시간 저장 후 최신 버전과 부하를 기준으로 목표 초안을 생성한다.

### 2. 대화 상태 및 카드 영속 저장

| 함수(제안) | 입력 | 반환(제안) | 구분 |
|---|---|---|---|
| `conversation_service.get_agent_state(db, user_id, conversation_id)` | 대화 ID | `AgentStateOut {agent_state, state_version}` | 조회, 신규 |
| `conversation_service.save_chat_turn(...)` | 기존 인자 + `assistant_ui_blocks`, `agent_state`, `expected_state_version` (선택 인자) | `Message` | 확장: 사용자·AI 메시지, 카드, 수집 상태를 원자적으로 저장 |
| `conversation_service.save_assistant_turn(db, user_id, conversation_id, *, assistant_content, assistant_ui_blocks, agent_state, expected_state_version)` | 첫 AI 메시지와 수집 상태 | `Message` | 신규: 가짜 사용자 메시지 없이 저장 |
| `onboarding_service.get_draft(db, user_id, conversation_id, draft_id)` | 대화·초안 ID | `OnboardingDraftOut {draft_id, kind, status, result, ...}` | 조회, 신규 |
| `onboarding_service.save_draft_turn(db, user_id, conversation_id, *, draft_input, expected_state_version, agent_state, user_content, assistant_content, replace_draft_id=None)` | 검증된 학기 또는 목표 초안, 상태, 표시 문구, 교체할 초안 ID | `DraftTurnOut {draft, assistant_message}` | 신규: 초안·카드·상태 원자적 저장 |
| `onboarding_service.close_draft_turn(db, user_id, conversation_id, draft_id, *, status, expected_state_version, agent_state, user_content, assistant_content)` | `superseded` 또는 `rejected`, 변경 후 수집 상태·메시지 | `DraftTurnOut` | 신규: 수정 대화 진입 또는 취소 |

- 기존 `save_chat_turn`은 `ui_blocks=[]`로 저장한다. 확장 시 기존 호출도 동작하도록 선택 인자의 기본값을 유지한다. `UiBlockType`에는 `semester_card`를 추가하고, 카드의 `ref`는 `api-spec.md` 계약에 맞게 검증한다.
- `agent_state`는 B2가 Pydantic으로 검증한 구조를 B1에 전달한다. B1은 `expected_state_version`을 비교하고 상태 저장 성공 시 `state_version`을 증가시킨다. 상태를 변경하는 호출은 버전 검증 필수이며, 기존 텍스트 전용 호출은 호환성을 유지한다. 버전 충돌은 `409`, 소유권 불일치는 `404`다.
- `draft_input`은 신규 `OnboardingDraftCreate` 스키마 제안이다. 학기는 `mode=create/update/reuse`, `semester_id`, `name`, `start_date`, `end_date`; 목표는 `semester_id`, `goals: list[GoalCreate]`, 계획용 참고 메타데이터를 사용한다. 목표 초안의 학기 스냅샷과 기준 계획 버전은 검증 시점의 서버 값으로 생성하고 최신 상태와 비교한다. LLM 또는 프론트가 정한 ID·버전을 신뢰하지 않는다.
- 서버가 UUID `draft_id`를 발급하고, 저장한 원본으로 pending 카드 데이터를 구성한다. 한 대화에 pending 초안은 최대 하나다. 수정이 유효하면 기존 초안을 `superseded`로 닫고 새 UUID를 발급한다. 목표 수정이 추가 질문을 필요로 하면 `close_draft_turn`으로 이전 초안을 닫고 수집 상태로 돌아가며, 새 카드가 준비될 때 발급한다. 잘못된 수정 요청은 기존 초안을 닫지 않는다.
- 초안 원본, 카드 메시지, 상태를 한 트랜잭션으로 반영한다. 중간 실패 시 함께 롤백한다. 카드에는 표시 정보만 담으며 실제 저장의 원본은 `OnboardingDraft.payload`다. 대화 삭제 시 미확정 초안을 제거하거나 접근 불가 처리하고 확정 업무 데이터는 유지한다.
- `get_draft`의 HTTP 응답은 API 명세대로 `draft_id`, `kind`, `status`, `result`만 공개한다. 내부 payload를 프론트의 확정 요청에서 다시 받지 않는다.

### 3. 학기·목표 확정 (일괄 저장 및 중복 방지)

| 함수(제안) | 입력 | 반환(제안) | 구분 |
|---|---|---|---|
| `onboarding_service.confirm_semester_draft(db, user_id, conversation_id, draft_id)` | 인증 사용자·대화·초안 ID | `SemesterDraftResult {draft_id, status, semester_id}` | 명시적 확정, 신규 |
| `onboarding_service.confirm_goal_draft(db, user_id, conversation_id, draft_id)` | 인증 사용자·대화·초안 ID | `GoalDraftResult {draft_id, status, goal_ids}` | 명시적 확정, 신규 |

- B2는 `ChatRequest.action.type`과 `draft_id`를 검증한 후 해당 함수를 호출한다. 자연어 승인 문구만으로 온보딩 확정 함수를 호출하지 않는다. `action`이 없는 기존 채팅·재계획 정책은 유지한다.
- B1은 한 트랜잭션 안에서 인증 사용자·대화·초안 소유권과 `kind` 및 상태를 검증하고, 동시 확정을 잠금으로 직렬화한다. 같은 초안이 `saved`면 저장된 최초 결과를 반환한다(중복 생성 금지). `superseded`/`rejected`는 `409`, 잘못된 종류는 `422`, 다른 사용자 또는 없는 대상은 `404`다.
- 학기 확정 시 기존 `create_semester`/`update_semester`의 날짜·중복 기간·영향 검증을 내부 헬퍼로 재사용한다. `reuse`는 기존 학기를 검증하고 재사용하며 새 학기를 생성하지 않는다. 기존 학기 스냅샷이나 현재 학기가 바뀌면 재확인한다. 학기 저장 또는 재사용 확정과 초안의 `saved` 상태 및 `result` 저장은 함께 커밋한다.
- 목표 확정 시 저장 당시의 현재 학기 ID와 초안의 `semester_id`, 학기 기간, `base_plan_version`, 최신 주차별 부하를 확인한다. 계획의 전제가 달라지면 저장하지 않고 `409`를 반환한다. B2는 최신 맥락을 읽고 새 초안을 만들어 다시 승인받는다. 가용 시간 제안값의 변경 등 버전으로 포착되지 않는 부하 변화도 재검증한다.
- 기존 `goal_service.create_goal`은 목표 1개와 그 마일스톤·작업만 한 트랜잭션으로 저장하며, 현재 구현에는 온보딩 초안 확인·전체 부하 검증이 없다. B1은 내부 목표 생성 헬퍼를 분리해 모든 `GoalCreate`를 같은 트랜잭션에서 저장한다. 공개 `create_goal()`을 반복 호출하거나 중첩 `db.begin()`을 사용하지 않는다.
- 모든 목표·마일스톤·작업 저장, 필요한 `plan_version` 증가, 초안의 `saved` 전환 및 실제 `goal_ids` 기록은 같은 트랜잭션에 포함한다. 중간 실패 시 모두 롤백한다. 반환 ID는 `goals[]` 순서를 따른다. 우선순위 등 참고 메타데이터는 `GoalCreate`에 전달하지 않는다. 기존 `deadline=null` 정책도 유지한다.
- B2는 커밋 성공 후 동일 `draft_id`의 `saved` 카드 및 실제 ID를 참조하는 `roadmap`/`task_card`를 구성한다. 확정 결과를 대화 상태 및 응답 메시지에 저장한다. 응답 저장 또는 네트워크 전송에 실패해도 이미 커밋된 업무 데이터를 다시 생성하지 않고, 초안 조회 또는 동일 확정 요청의 최초 결과로 복구한다. 확정과 함께 필요한 수집 상태 변경은 B1에서 버전 정책에 맞춰 반영하며, 응답 저장이 후속 대화의 최신 상태를 덮지 않도록 한다.

### 4. 첫 AI 메시지와 재확인 이벤트

| 함수(제안) | 입력 | 반환(제안) | 구분 |
|---|---|---|---|
| `onboarding_service.prepare_start(db, user_id, conversation_id, request_id)` | 대화 ID 또는 `None`, 요청 UUID | `ChatStartContext`: 선택 대화, 재시도 상태, 수집 상태, 재확인 후보 | 신규: 사용자·요청 ID 단위 시작 요청 식별 |
| `onboarding_service.finish_start(db, user_id, request_id, *, expected_state_version, agent_state, assistant_content, assistant_ui_blocks, followups)` | AI 메시지 또는 `None`, 상태, 재확인 이벤트 목록 | `ChatStartResult {conversation_id, assistant_message}` | 신규: 시작 결과·메시지·처리 기록 저장 |
| `onboarding_service.save_followup_turn(db, user_id, conversation_id, *, followups, expected_state_version, agent_state, user_content, assistant_content, assistant_ui_blocks)` | 재확인 이벤트와 메시지·상태 | `Message` | 신규: 일반 `/chat`에서 재확인 메시지와 처리 기록을 원자적으로 저장 |

- `/chat/start`는 F가 보낸 `request_id`를 사용자 단위로 중복 처리하고 재시도에는 기존 결과(같은 대화·메시지 ID 또는 `assistant_message:null`)를 반환한다. 새 대화 생성과 요청 ID 연결도 원자적으로 처리한다. 요청 기록의 실제 저장 모델·진행 중 요청의 회수/재시도 방식은 B1과 합의해야 한다. 동일 요청 중복 실행 방지와 실패 후 재시도 가능성을 모두 보장해야 한다.
- `prepare_start` 이후 LLM 응답을 기다리는 동안 DB 트랜잭션을 열지 않는다. `finish_start`에서 대화 상태와 재확인 후보를 재검증한다. 진행 중인 다른 요청이 먼저 처리했으면 기존 결과를 사용하거나 충돌로 재시도한다.
- `followups`는 `kind=goal_completed/semester_ended`, `target_id`의 목록이다. 기존 `complete_goal` 성공 이후 또는 첫 접속/일반 대화에서 실제 달성·학기 종료 여부를 조회한다. B1은 대상 소유권·실제 완료 상태·한국 날짜 기준 종료 여부와 미처리 여부를 검증한다. 여러 사유는 학기 종료를 우선하여 한 메시지로 합칠 수 있다.
- `OnboardingFollowup`의 `(user_id, kind, target_id)` 유니크 제약을 사용하여 동일 완료/종료 이벤트에 여러 대화에서 중복 질문하지 않는다. 실제 assistant 메시지와 처리 기록, 수집 상태를 함께 저장한다. 대화 삭제 후에도 이벤트 처리 기록은 남기고 대화 참조는 `null`로 처리한다. 사용자가 직접 설정을 요청하면 다시 수집할 수 있다.
- 현재 학기를 변경하지 않는다면 기존 학기 ID를 재사용한다. 학기가 끝나도 다른 진행 목표·실행 기록을 자동 삭제·완료·이월하지 않는다. 목표 저장은 학기 확인 이후에만 가능하나 일반 대화는 학기 정보가 없어도 가능하다.

### 5. 구현 분담 및 테스트 기준

| 영역 | B1 요청 사항 | B2 작업 |
|---|---|---|
| 상태 및 초안 | Conversation 필드·OnboardingDraft·OnboardingFollowup 모델/마이그레이션, 저장 서비스, 접근 제어 | 상태 직렬화/복원, 학기·목표 수집, 카드 생성 요청 |
| 확정 | 단일 트랜잭션 서비스, 잠금, 검증 및 기존 내부 저장 로직 재사용 | action 처리, 성공 결과로 카드·응답 구성, 오류 시 재확인 |
| 부하 | 신규 초안 합산 검증, 확정 시 최신 부하 확인 | 주차별 가용 시간 질문, 기존 즉시 기록 연결, 검증 결과 안내 |
| 첫 메시지 | 시작 요청 중복 처리, 후속 질문 기록 | `/chat/start` 및 일반 채팅 분기, 메시지 생성 |
| 메시지 | `UiBlockType` 확장, 카드·상태 저장 및 삭제 정책 | 실제/Mock 응답 계약 일치, F와 카드·버튼 연동 |

- 필수 테스트: 신규 사용자 학기 없음, 기존 학기 재사용, 미래 학기, 겹치는 기간 및 기간 축소 충돌, 주차별 가용 시간 미입력/변경, 여러 목표 중 하나 실패 시 전체 롤백, 동일 초안 동시/반복 확정, 다른 사용자·대화의 초안 접근, 이전 초안/잘못된 action 확정, 새로고침 후 상태 복원, 응답 유실 후 재시도, 대화 삭제, 목표 달성/학기 종료 중복 질문 방지, Mock·Real UI 계약 일치.
- 실제 구현 전에 신규 스키마의 타입·필수 인자·트랜잭션 경계, 시작 요청 저장 방식, 잠금 순서 및 B1/B2 파일 소유권을 합의한다. 이 문서만 수정해서는 신규 함수가 동작하지 않는다.

## 가짜 도구 대응표 (`agents/tools/mock_tools.py`)

| 가짜 도구 | 실제 함수 |
|---|---|
| `get_weekly_tasks(user_id, week_start)` | `task_service.list_tasks(db, user_id, week_start=...)` + 필요하면 `planning_service.get_load(...)` |
| `set_weekly_availability(user_id, week_start, available_minutes)` | `planning_service.set_availability(db, user_id, week_start, available_minutes, "chat")` |
| `apply_plan_change(user_id, proposal_id)` | `proposal_service.approve(db, user_id, proposal_id)` — 사용자 승인과 `pending_proposal_id` 확인 후에만 |

가짜 도구의 `estimate_minutes`는 실제 작업 객체에서 `est_minutes`다.

온보딩 Mock 확장안: 학기 조회/확정, 목표 초안 저장/확정, 시작·후속 질문, 상태 복원은 위 신규 계약과 동일한 입출력·오류 및 중복 확정 규칙을 모사한다. `AI_MODE=mock`에서도 인증·명시적 승인·실제 저장 경계를 우회하지 않는다. 순수 단위 테스트의 가짜 저장소 결과를 실제 사용자 DB 저장으로 안내하지 않는다.
