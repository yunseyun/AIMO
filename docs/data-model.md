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
| User 1:N Constraint | 사용자의 주간 가용 시간과 고정 일정을 저장한다. |
| Task 1:N ProgressEvent | 한 작업에 여러 번의 실행 기록과 정정 기록을 남길 수 있다. |
| User 1:N Conversation / Conversation 1:N Message | 한 사용자는 여러 대화를 가질 수 있고, 각 메시지는 한 대화에 속한다. |
| User 1:N ChangeProposal / ChangeProposal 1:N ChangeLog | 사용자는 여러 조정안을 받을 수 있다. 승인한 조정안 하나가 여러 필드를 변경할 수 있다. |
| User 1:N Memory | 개인화에 사용하는 선호와 확인된 습관은 사용자별로 관리한다. |
| User 1:N WeeklyReview / User 1:N Reward | 주간 회고와 보상 지급 이력은 사용자별로 관리한다. |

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
| User | `id`, `name` | `id`로 인증 사용자와 AIMO 데이터를 연결한다. |
| Semester | `id`, `user_id`, `name`, `start_date`, `end_date` | 한 사용자의 학기 이름과 기간을 저장한다. 종료일은 시작일보다 빠를 수 없다. |
| Goal | `id`, `user_id`, `semester_id`, `title`, `description`, `completion_criteria`, `deadline`, `status` | 학기 목표와 최종 달성 기준을 저장한다. `deadline = null`은 목표 마감 미정이다. 학기 종료일을 자동으로 마감일에 넣지 않는다. |
| Milestone | `id`, `goal_id`, `title`, `month_index`, `status` | 한 목표의 월별 중간 결과물을 저장한다. 설계안으로 `completion_criteria`를 추가하여 해당 결과물의 달성 기준을 기록한다. |
| Task | `id`, `goal_id`, `milestone_id`, `title`, `est_minutes`, `done_criteria`, `week_start`, `status`, `progress_percent` | 가까운 1~2주에 실행할 세부 작업을 저장한다. `milestone_id = null`이면 마일스톤 미연결, `week_start = null`이면 주 미배정이다. |

### 3.1 목표를 학기에 연결하는 방법

- 설계안: 새 목표를 확정할 때 서비스 백엔드가 사용자의 현재 학기를 확인해 `Goal.semester_id`를 저장한다. 기존 `POST /goals` 요청 형식은 유지한다.
- 현재 학기가 없거나 하나로 특정되지 않으면 목표를 저장하기 전에 학기 설정 또는 선택을 요청한다.
- 작업의 `milestone_id`가 있으면 해당 마일스톤의 `goal_id`와 작업의 `goal_id`가 같아야 한다.
- 목표 생성 요청의 `milestone_index`는 같은 요청 안에서 마일스톤을 찾기 위한 배열 인덱스다. 저장 후에는 실제 `milestone_id`로 연결한다.

### 3.2 계획을 세우는 기간

- 학기 전체에는 목표와 월별 결과물을 계획한다. 세부 작업은 가까운 1~2주 범위에서 구체화하고 이후 대화에서 추가한다.
- 이번 주 작업과 다음 주 작업은 각자의 `week_start`에 배정한다.
- `milestone_id`와 `week_start`는 독립적이다. 월별 결과물에 연결했더라도 어느 주에 실행할지는 나중에 정할 수 있다.

## 4. 가용 시간과 고정 일정

`Constraint`는 사용자에게 적용되는 시간 제약이다. `kind` 값에 따라 사용하는 필드를 구분한다. 아래 `kind` 이름은 설계안이다.

| 종류 | 주요 필드 | 저장 기준 |
|---|---|---|
| `weekly_availability` | `id`, `user_id`, `kind`, `week_start`, `available_minutes`, `buffer_ratio`, `updated_at` | 사용자와 주를 함께 식별한다. 같은 사용자가 같은 주의 값을 다시 입력하면 그 주의 최신 값을 적용한다. |
| `fixed_schedule` | `id`, `user_id`, `kind`, `title`, `day_of_week`, `start_time`, `end_time`, `valid_from`, `valid_until` | 설계안: 반복되는 수업·근로의 요일, 시작·종료 시각, 적용 기간을 저장한다. |

- 주간 부하 계산은 조회한 `week_start`에 배정된 `todo`·`partial` 작업만 대상으로 한다.
- 해당 주의 가용 시간 기록이 없으면 ‘시간 확인 필요’로 표시한다. 다른 주에 입력한 값을 자동으로 가져오지 않는다.
- 학생이 수업·근로를 제외하고 입력한 가용 시간에서는 고정 일정 시간을 다시 차감하지 않는다.

## 5. 작업 상태와 실행 기록

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| Task | `id`, `status`, `progress_percent` | 화면에 보여줄 작업의 현재 상태와 전체 진행률을 저장한다. |
| ProgressEvent | `id`, `task_id`, `status`, `percent`, `note`, `reason`, `actual_minutes`, `occurred_at` | 사용자가 보고한 개별 실행 기록을 저장한다. 실제 소요 시간을 말하지 않으면 `actual_minutes = null`이다. |

- `Task.status`는 `todo`, `partial`, `done`, `postponed`, `skipped`를 사용한다.
- `percent`는 해당 보고 시점의 전체 진행률이다. “어제 50%였고 오늘 70%까지 했어”라면 현재 진행률은 70%다.
- `reason`에는 사용자가 직접 말한 사유만 저장한다. 대상 작업이나 비율이 불분명하면 AI는 필요한 값을 확인한다.
- 설계안: 정정 기록에는 `corrects_event_id`를 둔다. 일반 실행 기록이면 `null`, 정정이면 같은 작업의 원래 이벤트 ID를 저장한다.
- 예를 들어 “완료가 아니라 절반이었어”라고 정정하면 원래 완료 이벤트를 보존하고 정정 이벤트를 추가한다. 현재 작업 상태와 진행률 갱신은 정정 이벤트 저장과 함께 처리한다.

## 6. 재계획 제안과 변경 이력

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| ChangeProposal | `id`, `user_id`, `status`, `reason`, `changes`, `new_available_minutes`, `impact` | AI가 제안한 변경 내용과 예상 영향을 저장한다. 설계안으로 주간 조정 대상인 `week_start`를 함께 저장한다. |
| ChangeLog | `id`, `proposal_id`, `task_id`, `field`, `before`, `after` | 승인으로 실제 바뀐 필드의 이전 값과 이후 값을 저장한다. 작업 외 변경이면 `task_id`는 `null`일 수 있다. |

- 제안을 만들면 `ChangeProposal.status = pending`이다. 이 시점에는 작업과 주간 가용 시간을 변경하지 않는다.
- 승인하면 작업 변경, 해당 주의 가용 시간 갱신, 변경 이력 저장, `approved` 상태 전환을 한 트랜잭션으로 처리한다.
- 거절하면 `rejected`로 전환한다. 이미 기록된 실행 실적은 유지한다.
- 주간 가용 시간 변경 로그는 `proposal_id`가 가리키는 조정안의 `user_id`, `week_start`로 변경 대상을 식별한다.
- 기존 지원 액션은 `postpone`과 `set_minutes`다. 마감·우선순위 변경과 승인 후 되돌리기는 API 계약이 정해지면 확장한다.

## 7. 대화와 메시지

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| Conversation | `id`, `user_id`, `created_at`, `updated_at` | 대화의 소유자와 세션을 관리한다. 설계안으로 `pending_proposal_id`를 두어 현재 대화에서 확인 중인 조정안을 가리킨다. |
| Message | `id`, `conversation_id`, `role`, `content`, `ui_blocks`, `created_at` | 개별 사용자 발화와 AI 응답을 순서대로 저장한다. MVP의 표시 역할은 `user`, `assistant`다. |

- 메시지는 하나의 대화에만 속한다. 카드가 없는 메시지의 `ui_blocks`는 빈 배열 `[]`이다.
- 재계획 카드는 `{"type":"replan_card","ref":{"proposal_id":12}}`와 같이 저장한다. 화면에 표시할 최신 상태는 해당 조정안에서 조회한다.
- `pending_proposal_id`는 현재 확인 중인 제안의 참조다. 실제 승인 여부는 항상 `ChangeProposal.status`에서 확인한다.
- 사용자가 “응, 그렇게 해줘”라고 하면 같은 사용자의 제안인지, 아직 `pending`인지, 어떤 제안인지 분명한지 확인한다. 모호하면 다시 묻는다. 승인·거절이 끝나면 대화의 해당 참조를 해제한다.

## 8. 기억·회고·보상

| 엔티티 | 주요 필드 | 저장 기준 |
|---|---|---|
| Memory | `id`, `user_id`, `kind`, `content`, `source`, `evidence`, `sample_size`, `status`, `last_confirmed_at`, `scope` | 사용자별 선호와 패턴을 저장한다. 출처, 확인 여부, 추천에 사용 중인지를 구분한다. |
| WeeklyReview | `id`, `user_id`, `period`, `metrics`, `narrative`, `references` | 회고 대상 기간, 서버가 계산한 수치, AI가 작성한 설명, 근거 기록을 연결한다. 주간 회고의 기간은 주간 계획과 같은 기준을 사용한다. |
| Reward | `id`, `user_id`, `amount`, `idempotency_key`, `created_at` 및 지급 대상 참조 | 어떤 성취로 얼마를 지급했는지 기록한다. 같은 성취를 다시 처리해도 중복 지급하지 않는다. |

### 기억을 구분하는 기준

- `kind = stated`는 사용자가 직접 말한 선호, `kind = inferred`는 실행 기록에서 추론한 패턴이다.
- `last_confirmed_at`은 사용자가 마지막으로 확인한 시각이다. 추론한 패턴은 확인 전까지 장기 추천에 적용하지 않는다.
- `status`는 추천 사용 여부다. 사용자가 이미 확인한 기억도 나중에 끌 수 있다.
- 현재 대화에서 한 말과 장기 기억은 별도로 저장한다. 예를 들어 “오늘 피곤해”라는 메시지 하나로 장기 습관을 만들지 않는다.
- 기억 끄기·삭제 후의 조회 및 추천 동작은 `service-policy.md`와 `api-spec.md`의 합의 내용을 따른다.