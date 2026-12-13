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
| User 1:1 AvailabilityPattern | 온보딩에서 받은 평일·주말 하루 가용 시간(기본 패턴)을 저장한다. |
| User 1:N WeeklyAvailability | 주차별 가용 시간을 저장한다. 사용자·주차마다 한 행이다. |
| User 1:N Constraint | 반복되는 고정 일정(수업·근로)을 저장한다. |
| Task 1:N ProgressEvent | 한 작업에 여러 번의 실행 기록과 정정 기록을 남길 수 있다. |
| User 1:N Conversation / Conversation 1:N Message | 한 사용자는 여러 대화를 가질 수 있고, 각 메시지는 한 대화에 속한다. |
| User 1:N ChangeProposal / ChangeProposal 1:N ChangeLog | 사용자는 여러 조정안을 받을 수 있다. 승인한 조정안 하나가 여러 필드를 변경할 수 있다. |
| User 1:N Memory | 개인화에 사용하는 선호와 확인된 습관은 사용자별로 관리한다. |
| User 1:N WeeklyReview | 주간 회고는 사용자별로 관리한다. |
| User 1:N RewardTarget / RewardTarget 1:N RewardTransaction | 보상 대상(작업·마일스톤·목표·주간 회고)마다 지급·회수 거래를 차례로 연결한다. |

체크리스트의 `PlanChange`는 재계획 전체를 가리킨다. 저장할 때는 사용자가 검토하는 제안인 `ChangeProposal`과 승인 후 실제 변경을 남기는 `ChangeLog`로 구분한다.

## 2. 공통 필드 표기

- `id`는 개별 레코드의 식별자이고, `goal_id` 같은 `*_id`는 다른 레코드에 대한 참조다.
- 설계안: 사용자 ID는 Supabase 인증 사용자의 UUID를 사용한다. 나머지 엔티티 ID는 기존 API 예시에 맞춰 정수로 통일한다.
- 날짜는 `YYYY-MM-DD`, 시간 길이는 정수 분으로 표현한다. `week_start`는 배정된 주의 월요일 날짜다.
- `created_at`처럼 시각이 필요한 값은 UTC로 저장하고, 화면 및 대화의 상대 날짜는 한국 시간으로 해석하는 안을 사용한다.
- `null`은 값이 없거나 아직 정하지 않았다는 뜻이다. 가용 시간 `0분`과 가용 시간 미입력은 서로 다른 상태다.
- 참조 대상은 같은 사용자의 데이터여야 한다. 사용자 ID는 인증 정보에서 확인한다.

## 3. 학기 목표와 실행 계획

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| User | `id`, `name`, `plan_version`, `reward_task_minutes`, `acorn_balance` | `id`로 인증 사용자와 AIMO 데이터를 연결한다. `plan_version`은 계획 버전(정수, 0부터)으로, 작업 배정·예상 시간·진행률·가용 시간이 바뀔 때마다 1씩 올린다(6번). `reward_task_minutes`·`acorn_balance`는 도토리 누적 분과 잔액이다(8번). |
| Semester | `id`, `user_id`, `name`, `start_date`, `end_date` | 한 사용자의 학기 이름과 기간을 저장한다. 종료일은 시작일보다 빠를 수 없다. |
| Goal | `id`, `user_id`, `semester_id`, `title`, `description`, `completion_criteria`, `deadline`, `status`, `completed_at` | 학기 목표와 최종 달성 기준을 저장한다. `status`는 `active`·`done`, `completed_at`은 사용자가 달성을 확인한 시각이다. `deadline = null`은 목표 마감 미정이다. 학기 종료일을 자동으로 마감일에 넣지 않는다. |
| Milestone | `id`, `goal_id`, `title`, `month_index`, `status`, `completed_at` | 한 목표의 월별 중간 결과물을 저장한다. `status`는 `todo`·`done`, `completed_at`은 사용자가 달성을 확인한 시각이다. 설계안으로 `completion_criteria`를 추가하여 해당 결과물의 달성 기준을 기록한다. |
| Task | `id`, `goal_id`, `milestone_id`, `title`, `est_minutes`, `reward_minutes`, `done_criteria`, `week_start`, `status`, `progress_percent` | 가까운 1~2주에 실행할 세부 작업을 저장한다. `milestone_id = null`이면 마일스톤 미연결, `week_start = null`이면 주 미배정이다. `reward_minutes`는 처음 계획에 들어갈 때의 예상 분으로 고정한 보상 분이다. |

- 보관: Goal·Milestone·Task는 `archived_at`(보관 시각, 미보관은 `null`)과 `archive_group_id`(함께 보관한 묶음)를 가진다. 상위 보관 시 하위도 같은 묶음으로 보관하고, 복원은 같은 묶음만 되살린다. 보관한 항목은 목록·로드맵·부하 계산에서 제외한다.

### 3.1 목표를 학기에 연결하는 방법

- 설계안: 새 목표를 확정할 때 서비스 백엔드가 사용자의 현재 학기를 확인해 `Goal.semester_id`를 저장한다. 기존 `POST /goals` 요청 형식은 유지한다.
- 현재 학기가 없거나 하나로 특정되지 않으면 목표를 저장하기 전에 학기 설정 또는 선택을 요청한다.
- 현재 학기는 종료일이 오늘(한국 날짜) 이후인 학기 중 시작일이 가장 빠른 학기다. 같은 사용자의 학기는 기간이 겹치지 않게 저장하므로(생성·수정 시 `409`) 현재 학기는 항상 하나로 정해진다.
- 작업의 `milestone_id`가 있으면 해당 마일스톤의 `goal_id`와 작업의 `goal_id`가 같아야 한다.
- 보관(초안): Goal·Milestone·Task에 `archived_at`(nullable)과 `archive_group_id`(nullable)를 둔다. 상위 항목을 보관하면 하위 항목에 같은 `archive_group_id`를 기록하고, 복원할 때 같은 묶음만 되살린다. 보관해도 지급한 도토리는 회수하지 않는다(`docs/api-spec.md` 보관·복원).
- 목표 생성 요청의 `milestone_index`는 같은 요청 안에서 마일스톤을 찾기 위한 배열 인덱스다. 저장 후에는 실제 `milestone_id`로 연결한다.

### 3.2 계획을 세우는 기간

- 학기 전체에는 목표와 월별 결과물을 계획한다. 세부 작업은 가까운 1~2주 범위에서 구체화하고 이후 대화에서 추가한다.
- 이번 주 작업과 다음 주 작업은 각자의 `week_start`에 배정한다.
- `milestone_id`와 `week_start`는 독립적이다. 월별 결과물에 연결했더라도 어느 주에 실행할지는 나중에 정할 수 있다.

## 4. 가용 시간과 고정 일정

가용 시간은 `docs/AIMO-S03-policy.md` 7·8번을 따른다. 기본 패턴과 주차별 값을 별도 테이블로 저장하고, 고정 일정은 `Constraint`에 둔다.

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| AvailabilityPattern | `user_id`, `weekday_minutes`, `weekend_minutes` | 사용자당 한 행. 온보딩에서 받은 평일·주말 하루 가용 시간(0 이상의 정수 분). 주간 기본값은 `5 × weekday_minutes + 2 × weekend_minutes`다. |
| WeeklyAvailability | `user_id`, `week_start`, `minutes`, `source`, `confirmed`, `updated_at` | `(user_id, week_start)` 유니크. `minutes`는 0 이상의 정수, `week_start`는 월요일. `source`는 `pattern` / `last_week` / `user` / `chat`, `confirmed`는 사용자 확인 여부다. |
| Constraint | `id`, `user_id`, `kind = fixed_schedule`, `title`, `day_of_week`, `start_time`, `end_time`, `valid_from`, `valid_until` | 설계안: 반복되는 수업·근로의 요일, 시작·종료 시각, 적용 기간을 저장한다. |

- 그 주에 `WeeklyAvailability` 행이 없으면 지난주 확정값(`source=last_week`), 그것도 없으면 기본 패턴 합계(`source=pattern`)로 `confirmed=false` 행을 만든다. 둘 다 없는 첫 사용 상태만 가용 시간 미입력이다.
- [좋아]는 같은 행을 `confirmed=true`로, [바꿀래]는 새 값과 `source=user`로, 대화로 바뀐 값은 `source=chat`으로 즉시 갱신한다. 기본 패턴은 바꾸지 않는다.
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
| Conversation | `id`, `user_id`, `title`, `pending_proposal_id`, `created_at`, `updated_at` | 대화의 소유자와 세션을 관리한다. `title`은 첫 사용자 메시지 앞 40자, `updated_at`은 마지막 메시지 시각이다. `pending_proposal_id`는 현재 대화에서 확인 중인 조정안을 가리킨다. |
| Message | `id`, `conversation_id`, `role`, `content`, `ui_blocks`, `created_at` | 개별 사용자 발화와 AI 응답을 순서대로 저장한다. MVP의 표시 역할은 `user`, `assistant`다. |

- 메시지는 하나의 대화에만 속한다. 카드가 없는 메시지의 `ui_blocks`는 빈 배열 `[]`이다.
- 재계획 카드는 `{"type":"replan_card","ref":{"proposal_id":12}}`와 같이 저장한다. 화면에 표시할 최신 상태는 해당 조정안에서 조회한다.
- `pending_proposal_id`는 현재 확인 중인 제안의 참조다. 실제 승인 여부는 항상 `ChangeProposal.status`에서 확인한다.
- 사용자가 “응, 그렇게 해줘”라고 하면 같은 사용자의 제안인지, 아직 `pending`인지, 어떤 제안인지 분명한지 확인한다. 모호하면 다시 묻는다. 승인·거절이 끝나면 대화의 해당 참조를 해제한다.

## 8. 기억·회고·보상

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| Memory | `id`, `user_id`, `kind`, `content`, `source`, `evidence`, `sample_size`, `status`, `last_confirmed_at`, `scope` | 사용자별 선호와 패턴을 저장한다. 출처, 확인 여부, 추천에 사용 중인지를 구분한다. |
| WeeklyReview | `id`, `user_id`, `week_start`, `metrics`, `narrative`, `references`, `created_at` | 회고 대상 기간, 서버가 계산한 수치, AI가 작성한 설명, 근거 기록을 연결한다. 주간 회고의 기간은 주간 계획과 같은 기준을 사용한다. `(user_id, week_start)` 유니크이며, 응답의 `period`는 `week_start`에서 계산한다. |
| RewardTarget | `id`, `user_id`, `reward_type`, `target_id` | 보상 대상. `UNIQUE(reward_type, target_id)`. `reward_type`은 `task` / `milestone` / `goal` / `weekly_review`이며, 주간 회고는 회고 ID를 대상으로 한다. |
| RewardTransaction | `id`, `reward_target_id`, `cause`, `minutes_delta`, `acorn_delta`, `created_at` | 지급·회수 거래. `cause`는 원인 이벤트(`progress_event:5`) 또는 1회 지급(`achieved`)이다. `(reward_target_id, cause)` 유니크로 같은 이벤트를 한 번만 처리한다. 최초 지급·정정 회수·재완료를 모두 보존한다. |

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