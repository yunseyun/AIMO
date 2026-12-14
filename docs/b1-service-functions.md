# B1 서비스 함수 목록 (B2 도구용)

B2(AI 백엔드)의 도구는 이 문서의 `app/services/` 함수를 감싼 얇은 래퍼다. **B2는 DB를 직접 조회·수정하지 않는다.** HTTP 계약과 동작 규칙은 `docs/api-spec.md`가 기준이고, 이 문서는 같은 동작을 Python 함수로 부르는 방법만 정리한다.

## 공통 규칙

- **인자:** 모든 함수는 `(db: AsyncSession, user_id: str, ...)`를 받는다. `user_id`는 `/chat` 요청의 인증 사용자(`deps.CurrentUserId`)다. LLM이 만든 값이나 요청 본문의 사용자 ID를 넣지 않는다.
- **세션:** 라우터에서 받은 `db`(`Depends(get_db)`)를 그대로 넘긴다. 함수마다 안에서 `async with db.begin()`으로 트랜잭션을 열고 닫는다. 그래서 다음을 지킨다.
  - 같은 세션으로 여러 함수를 **차례로** 불러도 된다.
  - 함수 호출 사이에 `db.execute()` 같은 직접 쿼리를 하지 않는다. 트랜잭션이 자동으로 열려 다음 함수의 `db.begin()`이 실패한다.
  - **AI 응답을 기다리는 동안 트랜잭션을 열어 두지 않는다**(S-03 12번). LLM 호출은 함수 호출 사이에 한다.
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
| **승인 필요** | 조정안을 만들고, 사용자가 승인해야 반영 | 작업 미루기·재배정·예상 시간 변경 |
| **B2 호출 금지** | 프론트 버튼 전용이거나 코드가 자동 처리 | 도토리 직접 지급, 작업 보관을 제외한 목표·마일스톤 보관, 프론트 전용 삭제 동작 |

## 함수 목록

### 사용자 · 학기 (`user_service`, `semester_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `semester_service.get_current_semester(db, user_id)` | — | `Semester` → `SemesterOut` | 조회 | 없으면 `404`. 목표 저장 전에 학기 설정을 안내할 때 |
| `semester_service.create_semester(db, user_id, SemesterCreate)` | `{name, start_date, end_date}` | `Semester` | 확인 후 | 겹치면 `409` |

### 목표 · 로드맵 (`goal_service`)

| 함수 | 입력 | 반환 | 구분 | 비고 |
|---|---|---|---|---|
| `create_goal(db, user_id, GoalCreate)` | 목표·마일스톤·가까운 1~2주 작업 | `Goal` → `GoalOut` | 확인 후 | 학기 없으면 `409`. 저장 후 `goal_card`·`roadmap` 블록 |
| `list_goals(db, user_id)` | — | `list[Goal]` | 조회 | 보관 제외 |
| `get_goal(db, user_id, goal_id)` | — | `Goal` | 조회 | |
| `get_roadmap(db, user_id, goal_id)` | — | `RoadmapOut` | 조회 | |
| `update_goal(db, user_id, goal_id, GoalUpdate)` | `{title?, description?, completion_criteria?}` | `Goal` | 확인 후 | 마감·우선순위는 받지 않음 |
| `add_milestone(db, user_id, goal_id, MilestoneCreate)` | `{title, month_index, completion_criteria}` | `Milestone` → `MilestoneOut` | 확인 후 | |
| `update_milestone(db, user_id, milestone_id, MilestoneUpdate)` | 보낸 필드만 | `Milestone` | 확인 후 | |
| `complete_milestone(db, user_id, milestone_id)` | — | `Milestone` | 확인 후 | 사용자가 결과물 완성을 확인했을 때. 도토리는 코드가 지급 |
| `complete_goal(db, user_id, goal_id)` | — | `Goal` | 확인 후 | 같음 |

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
| `add_message(db, user_id, conversation_id, MessageCreate)` | `{role: user·assistant, content, ui_blocks}` | `Message` | 사용자 발화와 AI 응답을 각각 저장. AI 응답의 `message_id`를 `/chat` 응답에 넣는다. `ui_blocks.type`은 api-spec의 7개만 |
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

## 가짜 도구 대응표 (`agents/tools/mock_tools.py`)

| 가짜 도구 | 실제 함수 |
|---|---|
| `get_weekly_tasks(user_id, week_start)` | `task_service.list_tasks(db, user_id, week_start=...)` + 필요하면 `planning_service.get_load(...)` |
| `set_weekly_availability(user_id, week_start, available_minutes)` | `planning_service.set_availability(db, user_id, week_start, available_minutes, "chat")` |
| `apply_plan_change(user_id, proposal_id)` | `proposal_service.approve(db, user_id, proposal_id)` — 사용자 승인과 `pending_proposal_id` 확인 후에만 |

가짜 도구의 `estimate_minutes`는 실제 작업 객체에서 `est_minutes`다.
