# AIMO 데이터 모델 명세

이 문서는 AIMO의 주요 엔티티, 엔티티 간 관계, 데이터 저장 기준을 정의한다. 부하 계산과 재계획의 동작 원리는 `domain-design.md`, 외부 요청·응답 형식은 `api-spec.md`를 따른다.

기존 문서에서 확정한 상태값은 그대로 사용한다. 이 문서에서 새로 제안하는 필드와 저장 방식은 팀 검토 전까지 설계안으로 취급한다.

## 1. 주요 엔티티와 관계

| 관계 | 의미 |
|---|---|
| User 1:N Semester | 한 사용자는 여러 학기를 등록할 수 있다. |
| Semester 1:N Goal | 한 학기에는 여러 목표가 속한다. |
| Goal 1:N Milestone | 학기 목표를 월별 중간 결과물로 나눈다. |
| Goal 1:N Task | 각 세부 작업은 반드시 하나의 목표에 속한다. |
| Milestone 1:N Task | 세부 작업은 한 마일스톤에 연결할 수 있다. 아직 연결하지 않은 작업도 허용한다. |
| User 1:1 AvailabilityPattern | 초기 채팅 또는 설정에서 받은 평일·주말 하루 가용 시간(기본 패턴)을 저장한다. |
| User 1:N WeeklyAvailability | 주차별 가용 시간을 저장한다. 사용자·주차마다 한 행이다. |
| User 1:N Constraint | 반복되는 고정 일정(수업·근로)을 저장한다. |
| Task 1:N ProgressEvent | 한 작업에 여러 번의 실행 기록과 정정 기록을 남길 수 있다. |
| User 1:N Conversation / Conversation 1:N Message | 한 사용자는 여러 대화를 가질 수 있고, 각 메시지는 한 대화에 속한다. |
| Conversation 1:N OnboardingDraft (설계안) | 학기·목표의 확인 대기 초안과 확정 결과를 대화별로 관리한다. |
| User 1:N OnboardingFollowup (설계안) | 목표 달성·학기 종료에 따른 재확인 질문의 처리 여부를 사용자 단위로 관리한다. |
| User 1:N ChangeProposal / ChangeProposal 1:N ChangeLog | 사용자는 여러 조정안을 받을 수 있다. 승인한 조정안 하나가 여러 필드를 변경할 수 있다. |
| User 1:N Memory | 개인화에 사용하는 선호와 확인된 습관은 사용자별로 관리한다. |
| User 1:N WeeklyReview | 주간 회고는 사용자별로 관리한다. |
| User 1:N RewardTarget / RewardTarget 1:N RewardTransaction | 보상 대상(작업·마일스톤·목표·주간 회고·먹이주기)마다 지급·회수 거래를 차례로 연결한다. |

체크리스트의 `PlanChange`는 재계획 전체를 가리킨다. 저장할 때는 사용자가 검토하는 제안인 `ChangeProposal`과 승인 후 실제 변경을 남기는 `ChangeLog`로 구분한다.

## 2. 공통 필드 표기

- `id`는 개별 레코드의 식별자이고, `goal_id` 같은 `*_id`는 다른 레코드에 대한 참조다.
- 설계안: 사용자 ID는 Supabase 인증 사용자의 UUID를 사용한다. 나머지 엔티티 ID는 기존 API 예시에 맞춰 정수로 통일한다. 단, 신규 `OnboardingDraft.draft_id`는 서버가 발급한 UUID 문자열을 사용한다(설계안).
- 날짜는 `YYYY-MM-DD`, 시간 길이는 정수 분으로 표현한다. `week_start`는 배정된 주의 월요일 날짜다.
- `created_at`처럼 시각이 필요한 값은 UTC로 저장하고, 화면 및 대화의 상대 날짜는 한국 시간으로 해석하는 안을 사용한다.
- `null`은 값이 없거나 아직 정하지 않았다는 뜻이다. 가용 시간 `0분`과 가용 시간 미입력은 서로 다른 상태다.
- 참조 대상은 같은 사용자의 데이터여야 한다. 사용자 ID는 인증 정보에서 확인한다.

## 3. 학기 목표와 실행 계획

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| User | `id`, `name`, `plan_version`, `reward_task_minutes`, `acorn_balance` | `id`로 인증 사용자와 AIMO 데이터를 연결한다. `plan_version`은 계획 버전(정수, 0부터)으로, 작업 배정·예상 시간·진행률·가용 시간이 바뀔 때마다 1씩 올린다(6번). `reward_task_minutes`·`acorn_balance`는 도토리 누적 분과 잔액이다(8번). |
| Semester | `id`, `user_id`, `name`, `start_date`, `end_date` | 채팅에서 확인한 학기·방학의 이름과 기간을 저장한다. 종료일은 시작일보다 빠를 수 없고 같은 사용자의 학기 기간은 겹치지 않는다. 기존 필드는 유지한다. |
| Goal | `id`, `user_id`, `semester_id`, `title`, `description`, `completion_criteria`, `deadline`, `status`, `completed_at` | 학기 목표와 최종 달성 기준을 저장한다. `status`는 `active`·`done`, `completed_at`은 사용자가 달성을 확인한 시각이다. `deadline = null`은 목표 마감 미정이다. 학기 종료일을 자동으로 마감일에 넣지 않는다. |
| Milestone | `id`, `goal_id`, `title`, `month_index`, `status`, `completed_at` | 한 목표의 월별 중간 결과물을 저장한다. `status`는 `todo`·`done`, `completed_at`은 사용자가 달성을 확인한 시각이다. 설계안으로 `completion_criteria`를 추가하여 해당 결과물의 달성 기준을 기록한다. |
| Task | `id`, `goal_id`, `milestone_id`, `title`, `est_minutes`, `reward_minutes`, `done_criteria`, `week_start`, `status`, `progress_percent` | 가까운 1~2주에 실행할 세부 작업을 저장한다. `milestone_id = null`이면 마일스톤 미연결, `week_start = null`이면 주 미배정이다. `reward_minutes`는 처음 계획에 들어갈 때의 예상 분으로 고정한 보상 분이다. |

- 보관: Goal·Milestone·Task는 `archived_at`(보관 시각, 미보관은 `null`)과 `archive_group_id`(함께 보관한 묶음)를 가진다. 상위 보관 시 하위도 같은 묶음으로 보관하고, 복원은 같은 묶음만 되살린다. 보관한 항목은 목록·로드맵·부하 계산에서 제외한다.

### 3.1 목표를 학기에 연결하는 방법

- 학기 정보가 없어도 대화는 생성할 수 있다. 학기 초안은 실제 Semester와 구분하고 사용자가 확인한 뒤에만 생성·수정한다(7.2).
- 새 목표를 확정할 때 서비스 백엔드가 현재 학기를 조회하고, 초안에 저장된 `semester_id`와 일치하는지 검증한 뒤 `Goal.semester_id`를 저장한다. 기존 `POST /goals`의 단일 목표 요청 형식은 유지하며, 여러 목표의 채팅 확정에는 별도의 B1 일괄 저장 서비스 계약을 추가한다(설계안).
- 현재 학기는 종료일이 오늘(한국 날짜)과 같거나 이후인 학기 중 시작일이 가장 빠른 학기다. 같은 사용자의 학기는 기간이 겹치지 않게 저장한다(생성·수정 시 `409`). 조회 결과가 없으면 학기 정보를 수집하고, 미래 학기가 조회되면 3.2의 기준을 적용한다.
- 목표 달성 시 같은 학기를 재사용하고, 학기 종료 시 기존 학기·목표·작업·실행 기록을 보존한다. 미완료 목표의 완료·이월이나 기존 목표의 학기 변경을 자동으로 수행하지 않는다.
- 작업의 `milestone_id`가 있으면 해당 마일스톤의 `goal_id`와 작업의 `goal_id`가 같아야 한다.
- 보관(초안): Goal·Milestone·Task에 `archived_at`(nullable)과 `archive_group_id`(nullable)를 둔다. 상위 항목을 보관하면 하위 항목에 같은 `archive_group_id`를 기록하고, 복원할 때 같은 묶음만 되살린다. 보관해도 지급한 도토리는 회수하지 않는다(`docs/api-spec.md` 보관·복원).
- 목표 생성 요청의 `milestone_index`는 같은 요청 안에서 마일스톤을 찾기 위한 배열 인덱스다. 저장 후에는 실제 `milestone_id`로 연결한다.

### 3.2 계획을 세우는 기간

- 학기 전체에는 목표와 월별 결과물을 계획한다. 세부 작업은 가까운 1~2주 범위에서 구체화하고 이후 대화에서 추가한다.
- 이번 주 작업과 다음 주 작업은 각자의 `week_start`에 배정한다.
- 설계안: 미래 학기를 미리 등록하면 계획 기준일은 `max(오늘, 학기 시작일)`로 정하고 학기 기간과 겹치는 주에만 초기 작업을 배정한다. Planner의 기간 검증·주차 계산에도 같은 기준을 적용한다.
- `milestone_id`와 `week_start`는 독립적이다. 월별 결과물에 연결했더라도 어느 주에 실행할지는 나중에 정할 수 있다.

## 4. 가용 시간과 고정 일정

가용 시간은 `docs/AIMO-S03-policy.md` 7·8번을 따른다. 기본 패턴과 주차별 값을 별도 테이블로 저장하고, 고정 일정은 `Constraint`에 둔다.

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| AvailabilityPattern | `user_id`, `weekday_minutes`, `weekend_minutes` | 사용자당 한 행. 초기 채팅 또는 설정에서 확인한 평일·주말 하루 가용 시간(0 이상의 정수 분). 주간 기본값은 `5 × weekday_minutes + 2 × weekend_minutes`다. |
| WeeklyAvailability | `user_id`, `week_start`, `minutes`, `source`, `confirmed`, `updated_at` | `(user_id, week_start)` 유니크. `minutes`는 0 이상의 정수, `week_start`는 월요일. `source`는 `pattern` / `last_week` / `user` / `chat`, `confirmed`는 사용자 확인 여부다. |
| Constraint | `id`, `user_id`, `kind = fixed_schedule`, `title`, `day_of_week`, `start_time`, `end_time`, `valid_from`, `valid_until` | 설계안: 반복되는 수업·근로의 요일, 시작·종료 시각, 적용 기간을 저장한다. |

- 그 주에 `WeeklyAvailability` 행이 없으면 지난주 확정값(`source=last_week`), 그것도 없으면 기본 패턴 합계(`source=pattern`)로 `confirmed=false` 행을 만든다. 둘 다 없는 첫 사용 상태만 가용 시간 미입력이다.
- [좋아]는 같은 행을 `confirmed=true`로, [바꿀래]는 새 값과 `source=user`로, 대화로 바뀐 값은 `source=chat`으로 즉시 갱신한다. 기본 패턴은 바꾸지 않는다.
- 목표 설정 대화의 `weekly_available_minutes`도 적용 주차와 사용자 의사가 명확할 때 해당 `week_start`의 `minutes`로 저장한다(`source=chat`, `confirmed=true`). 주차가 모호하면 확인하고, 목표별 가용 시간으로 말한 값을 전체 사용자 가용 시간으로 임의 합산하지 않는다. 목표 초안의 거절·수정은 이미 확인한 가용 시간 기록을 취소하지 않는다.
- 가용 시간 변경은 [실행 취소]할 수 있도록 변경 전 값·출처·확인 상태를 이력으로 남긴다. 구현: `AvailabilityChange(user_id, week_start, kind = set/confirm/undo, before_minutes·source·confirmed, after_*, undone_by_id)`. `before_*`가 `null`이면 변경 전 행이 없었다는 뜻이다.
- 여유 비율은 서버 설정값 하나(MVP 20%)로 관리하며 행에 저장하지 않는다.
- 주간 부하 계산은 조회한 `week_start`에 배정된 `todo`·`partial` 작업만 대상으로 한다.
- 학생이 수업·근로를 제외하고 입력한 가용 시간에서는 고정 일정 시간을 다시 차감하지 않는다.

## 5. 작업 상태와 실행 기록

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| Task | `id`, `status`, `progress_percent` | 화면에 보여줄 작업의 현재 상태와 전체 진행률을 저장한다. |
| ProgressEvent | `id`, `task_id`, `status`, `percent`, `note`, `reason`, `actual_minutes`, `performed_on`, `recorded_at`, `corrects_event_id` | 사용자가 보고한 개별 실행 기록을 저장한다. 실제 소요 시간을 말하지 않으면 `actual_minutes = null`이다. |

- `Task.status`는 `todo`, `partial`, `done`, `postponed`, `skipped`를 사용한다.
- `performed_on`은 사용자가 실제로 작업한 한국 날짜(`DATE`)다. 날짜 언급이 없으면 입력 당시 한국 날짜다. `recorded_at`은 서버가 기록을 접수한 시각(`TIMESTAMPTZ`, UTC)이다. 월요일 00:10에 “어제 했어”라고 하면 `performed_on`은 전날 일요일이다.
- `partial`의 `percent`는 1~99 정수가 필수다. 누락되거나 범위를 벗어나면 저장하지 않는다.
- `percent`는 해당 보고 시점의 전체 진행률이다. “어제 50%였고 오늘 70%까지 했어”라면 현재 진행률은 70%다.
- `reason`에는 사용자가 직접 말한 사유만 저장한다. 대상 작업이나 비율이 불분명하면 AI는 필요한 값을 확인한다.
- 구현: `ProgressEvent`에 `kind`(`record`·`correction`·`undo`)와 이벤트 직전 작업 상태 `prev_status`·`prev_percent`·`prev_week_start`를 저장해 정정·취소 시 복원한다. `status`·`percent`는 이벤트 적용 후 상태다.
- 설계안: 정정 기록에는 `corrects_event_id`를 둔다. 일반 실행 기록이면 `null`, 정정이면 같은 작업의 원래 이벤트 ID를 저장한다.
- 예를 들어 “완료가 아니라 절반이었어”라고 정정하면 원래 완료 이벤트를 보존하고 정정 이벤트를 추가한다. 정정 이벤트는 원래 `performed_on`을 유지하고 `recorded_at`만 새로 기록한다. 현재 작업 상태·진행률 갱신, 계획 버전 증가, 해당 시 도토리 회수 거래는 정정 이벤트 저장과 함께 처리한다.
- `postponed`로 바뀐 작업은 `week_start = null`(미배정)이 된다. 진행률과 이력은 보존하고, 새 주에 다시 배정되면 진행률 0%는 `todo`, 1~99%는 `partial`로 돌아간다.

## 6. 재계획 제안과 변경 이력

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| ChangeProposal | `id`, `user_id`, `week_start`, `base_plan_version`, `approved_plan_version`, `status`, `reason`, `changes`, `impact` | AI가 제안한 작업 재배치와 예상 영향을 저장한다. `base_plan_version`은 생성 시점의 `User.plan_version`이다. `approved_plan_version`은 승인 직후의 `plan_version`(승인 전 `null`)으로, 되돌리기 가능 여부를 판단한다. `status`는 `pending`·`approved`·`rejected`·`reverted`. 가용 시간 변경은 조정안에 담지 않는다. |
| ChangeLog | `id`, `proposal_id`, `kind`, `task_id`, `field`, `before`, `after`, `created_at` | 승인(`kind = apply`)이나 되돌리기(`kind = revert`)로 실제 바뀐 필드의 이전 값과 이후 값을 저장한다. 되돌리기 이력은 같은 `proposal_id`로 `before`/`after`를 반대로 기록한다. 작업 외 변경이면 `task_id`는 `null`일 수 있다. |

- 사용자가 말한 가용 시간은 조정안을 만들기 전에 `WeeklyAvailability`에 즉시 기록한다(4번).
- 제안을 만들면 `ChangeProposal.status = pending`이다. 이 시점에는 작업 배정을 변경하지 않는다.
- 승인하면 현재 `plan_version`과 `base_plan_version`을 비교한다. 같으면 작업 변경, `plan_version` 증가, 변경 이력 저장, `approved` 상태 전환을 한 트랜잭션으로 처리한다. 다르면 아무것도 바꾸지 않고 충돌로 응답한다.
- 거절하면 `rejected`로 전환한다. 이미 기록된 실행 실적과 가용 시간은 유지한다.
- 승인 후 되돌리면(초안) 현재 `plan_version`과 `approved_plan_version`을 비교한다. 같으면 변경 전 값 복원, `plan_version` 증가, `revert` 이력 저장, `reverted` 상태 전환을 한 트랜잭션으로 처리한다. 다르면 거부한다(`docs/api-spec.md` 재계획 되돌리기).
- 대화를 삭제하면 그 대화가 가리키던 `pending` 조정안은 `rejected`로 전환한다(초안).
- 지원 액션은 `postpone`, `set_minutes`, `assign_week`다. 마감·우선순위 변경은 API 계약이 정해지면 확장한다.

## 7. 대화와 메시지

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| Conversation | `id`, `user_id`, `title`, `pending_proposal_id`, `created_at`, `updated_at` | 대화의 소유자와 세션을 관리한다. `title`은 첫 사용자 메시지 앞 40자, `updated_at`은 마지막 메시지 시각이다. `pending_proposal_id`는 현재 대화에서 확인 중인 조정안을 가리킨다. 설계안으로 `agent_state`(JSON), `state_version`(정수)을 추가한다(7.1). |
| Message | `id`, `conversation_id`, `role`, `content`, `ui_blocks`, `created_at` | 개별 사용자 발화와 AI 응답을 순서대로 저장한다. MVP의 표시 역할은 `user`, `assistant`다. |

- 메시지는 하나의 대화에만 속한다. 카드가 없는 메시지의 `ui_blocks`는 빈 배열 `[]`이다.
- 재계획 카드는 `{"type":"replan_card","ref":{"proposal_id":12}}`와 같이 저장한다. 화면에 표시할 최신 상태는 해당 조정안에서 조회한다.
- `pending_proposal_id`는 현재 확인 중인 제안의 참조다. 실제 승인 여부는 항상 `ChangeProposal.status`에서 확인한다.
- 사용자가 “응, 그렇게 해줘”라고 하면 같은 사용자의 제안인지, 아직 `pending`인지, 어떤 제안인지 분명한지 확인한다. 모호하면 다시 묻는다. 승인·거절이 끝나면 대화의 해당 참조를 해제한다.

### 7.1 대화별 AI 수집 상태 (설계안)

- `Conversation.agent_state`(JSON, 기본값 `{}`)는 수집 중인 학기 정보, 기존 B2의 `GoalConversationContext`에 필요한 목표 후보·직전 질문·확인 대화·Planner 맥락, 진행 단계, 참조 중인 `draft_id`, 상태 스키마 버전을 저장한다. 목표 후보의 필수 정보와 명시적 미정 상태를 보존한다.
- 진행 단계 예시: `idle` / `collecting_semester` / `awaiting_semester_confirmation` / `collecting_goal` / `awaiting_goal_confirmation`. 구체적인 B2 상태 구조는 구현 시 Pydantic으로 검증한다. 재계획의 `pending_proposal_id`와 별도로 관리한다.
- `Conversation.state_version`(정수, 기본값 0)은 대화 상태 갱신 때 증가한다. 저장 시 조회한 버전과 비교하여 동시에 진행한 요청이 최신 상태를 덮어쓰지 않도록 한다. 충돌하면 최신 상태를 조회해 다시 처리하거나 사용자에게 재시도를 요청한다.
- B2는 대화 상태를 직접 DB에 쓰지 않고 B1의 대화 상태 조회·갱신 서비스를 사용한다. 상태와 해당 AI 메시지·카드는 함께 저장한다. 첫 AI 인사 역시 실제 assistant 메시지로 저장하며, 첫 사용자 메시지 전까지 대화 제목은 `null`일 수 있다.
- 최근 메시지는 LLM의 대화 맥락으로 사용하지만, 승인할 초안의 내용을 최근 메시지에서 재구성하지 않는다. 확정에 사용할 원본은 7.2의 서버 초안이다.

### 7.2 학기·목표 확인 초안 (설계안)

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| OnboardingDraft | `draft_id`, `conversation_id`, `kind`, `semester_id`, `payload`, `base_semester_snapshot`, `base_plan_version`, `status`, `result`, `created_at`, `decided_at` | 확인 대기 중인 학기 정보 또는 목표·계획 초안. 서버가 발급한 `draft_id`를 PK로 사용한다. 사용자 소유권은 Conversation을 통해 확인한다. |

- `kind`는 `semester` / `goal`이다. `semester_id`는 새 학기 생성 초안일 때 `null`, 기존 학기 수정·재확인 초안 및 목표 초안일 때 실제 학기 ID를 저장한다.
- `payload`(JSON)는 서버가 검증한 내용이다. 학기 초안은 `name`, `start_date`, `end_date`와 생성·수정·재사용 구분을, 목표 초안은 `GoalCreate` 형식의 `goals[]`(목표·마일스톤·작업)를 저장한다. 우선순위 등 계획용 참고 정보는 필요 시 별도 메타데이터로 저장하고 B1의 `GoalCreate`에 넘기지 않는다.
- `base_semester_snapshot`은 초안이 참조하는 기존 학기의 ID·이름·기간 등 확인 시점 정보다(신규 학기 생성 초안이면 `null`). `base_plan_version`은 목표 초안 생성 시점의 `User.plan_version`이다(학기 초안이면 `null`). 확정 시 학기 정보·주차별 부하 등 실제 최신 상태를 다시 검증한다.
- `status`는 `pending` / `saved` / `superseded` / `rejected`다. 한 대화에는 확정 가능한 `pending` 온보딩 초안을 최대 하나만 둔다. 수정하면 기존 초안을 `superseded`로 닫고 새 `draft_id`를 발급한다. 취소하면 `rejected`로 닫는다. 닫힌 초안은 확정할 수 없다.
- `result`(JSON, 확정 전 `null`)에는 실제 저장된 `semester_id` 또는 `goal_ids[]` 등 확정 결과를 저장한다. 확정 요청의 인증 사용자·대화·초안 종류·상태를 검증하며, 다른 사용자의 초안은 404로 처리한다. 같은 대화의 동일 `draft_id`가 이미 `saved`라면 최초 결과를 반환한다.
- 학기 생성·수정 또는 모든 목표·마일스톤·작업 저장과 초안의 `saved` 전환 및 결과 기록은 동일한 B1 트랜잭션으로 처리한다. 동시 확정에도 중복 생성되지 않도록 잠금/조건부 갱신을 사용한다. 실패 시 실제 데이터와 초안 확정 상태를 함께 롤백한다. 학기나 부하가 달라져 재확인이 필요하면 확정하지 않고 새 초안을 만든다. 기존 단일 목표 서비스의 반복 호출로 일괄 저장을 대체하지 않는다.
- `Message.ui_blocks`에는 `semester_card` / `goal_card`의 표시용 데이터와 `draft_id`를 저장한다. 과거 카드의 최신 확정 가능 여부는 항상 서버 초안 상태로 판단한다. 저장 후 동일 `draft_id`의 `saved` 카드와 실제 ID를 반환하여 기존 카드 표시를 갱신한다. 정확한 카드 형식은 `api-spec.md`에서 정의한다.
- 대화 삭제 시 소속 수집 상태와 초안도 삭제하거나 접근 불가 처리한다. 이미 확정한 학기·목표·작업 및 실행 기록은 삭제하지 않는다. 삭제된 대화의 초안은 더 이상 확정할 수 없다.

### 7.3 목표 달성·학기 종료 재확인 (설계안)

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| OnboardingFollowup | `id`, `user_id`, `kind`, `target_id`, `asked_at`, `conversation_id` | 목표 달성 또는 학기 종료를 계기로 AI가 재확인 질문을 전달한 사실을 사용자 단위로 기록한다. |

- `kind`는 `goal_completed` / `semester_ended`, `target_id`는 해당 Goal 또는 Semester의 ID다. `(user_id, kind, target_id)`를 유니크로 하여 여러 대화에서 동일한 계기의 질문이 반복되지 않게 한다. 원본 엔티티의 소유권과 실제 달성·종료 상태를 B1이 검증한다.
- 실제 목표 달성 저장 후 또는 학기 종료 뒤 첫 접속·대화에서 해당 기록을 확인한다. 아직 질문하지 않았다면 재확인 메시지를 생성하고, 메시지 저장과 처리 기록을 함께 반영한다. `asked_at`은 질문한 시점이며 학기 정보 확정 시점과 다르다. 응답을 받기 전에는 7.1의 수집 상태를 유지한다.
- 대화 삭제 후에도 같은 완료·종료 이벤트가 자동으로 재질문되지 않도록 처리 기록을 유지하고, 삭제된 대화 참조는 `null`로 처리한다. 사용자가 명시적으로 학기 설정을 요청하면 언제든 재개할 수 있다.

## 8. 기억·회고·보상

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| Memory | `id`, `user_id`, `kind`, `content`, `source`, `evidence`, `sample_size`, `status`, `last_confirmed_at`, `scope` | 사용자별 선호와 패턴을 저장한다. 출처, 확인 여부, 추천에 사용 중인지를 구분한다. |
| WeeklyReview | `id`, `user_id`, `week_start`, `metrics`, `narrative`, `references`, `created_at` | 회고 대상 기간, 서버가 계산한 수치, AI가 작성한 설명, 근거 기록을 연결한다. 주간 회고의 기간은 주간 계획과 같은 기준을 사용한다. `(user_id, week_start)` 유니크이며, 응답의 `period`는 `week_start`에서 계산한다. |
| RewardTarget | `id`, `user_id`, `reward_type`, `target_id` | 보상 대상. `UNIQUE(user_id, reward_type, target_id)`. `reward_type`은 `task` / `milestone` / `goal` / `weekly_review` / `feed`이며, 주간 회고는 회고 ID를 대상으로 한다. `feed`는 사용자마다 `target_id = 0`인 대상 하나에 먹이 거래를 모은다. |
| RewardTransaction | `id`, `reward_target_id`, `cause`, `minutes_delta`, `acorn_delta`, `created_at` | 지급·회수 거래. `cause`는 원인 이벤트(`progress_event:5`), 1회 지급(`achieved`), 먹이주기(`feed:<uuid>`, `acorn_delta = -1`)다. 회수로 `User.acorn_balance`는 음수가 될 수 있다(먹이를 준 뒤 완료 취소). `(reward_target_id, cause)` 유니크로 같은 이벤트를 한 번만 처리한다. 최초 지급·정정 회수·재완료를 모두 보존한다. |

### 도토리 지급 기준

- `docs/AIMO-S03-policy.md` 11번을 따른다. 작업은 고정 예상 분을 누적해 `floor(누적 분 / 30)`의 변화량만 지급·회수하고, 마일스톤 10개·목표 30개·주간 회고 3개를 대상별 1회 지급한다.
- 작업별 보상 분은 그 작업이 처음 승인된 계획에 들어갈 때의 예상 분으로 고정한다. 승인된 계획에 없던 작업과 부분 완료는 보상하지 않는다.
- 상태 변경·누적 분·거래·잔액은 같은 트랜잭션에서 갱신하고, 사용자별 누적 행을 잠가 동시 완료를 처리한다.

### 기억을 구분하는 기준

- `kind = stated`는 사용자가 직접 말한 선호, `kind = inferred`는 실행 기록에서 추론한 패턴이다.
- `last_confirmed_at`은 사용자가 마지막으로 확인한 시각이다. 추론한 패턴은 확인 전까지 장기 추천에 적용하지 않는다.
- `status`는 추천 사용 여부다. 사용자가 이미 확인한 기억도 나중에 끌 수 있다.
- 현재 대화에서 한 말과 장기 기억은 별도로 저장한다. 예를 들어 “오늘 피곤해”라는 메시지 하나로 장기 습관을 만들지 않는다.
- 기억 끄기·삭제 후의 조회 및 추천 동작은 `service-policy.md`와 `api-spec.md`의 합의 내용을 따른다.