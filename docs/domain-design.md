# 도메인 설계

실제 구현 진행 현황은 `docs/roadmap.md`가 기준이다. 아래 표의 "상태"는 설계 성숙도: **확정**(구조 합의됨, 이대로 구현) / **초안**(구현 전 합의 필요).
엔티티별 저장 필드, 참조 관계, `null`의 의미는 [데이터 모델 명세](./data-model.md)를 기준으로 한다. 아래 엔티티 표는 설계 상태를 요약하며, 부하 계산·재계획 승인·기억 활용 규칙은 이 문서에서 관리한다.

## 엔티티

| 엔티티 | 설명 | 주요 필드 | 상태 |
|---|---|---|---|
| `User` | 사용자 (Supabase 인증 ID와 연결) | name, (auth id), plan_version | 확정(최소) |
| `Semester` | 채팅에서 수집·확인하는 목표 관리 기간(학기·방학) | user_id, name, start_date, end_date | 초안 |
| `Goal` | 학기 목표 | user_id, semester_id, title, description, completion_criteria, deadline(NULL=미확정), status | 확정(semester_id는 초안) |
| `Milestone` | 월별 중간 결과물 | goal_id, title, month_index, status | 확정 |
| `Task` | 가까운 실행 작업 | goal_id, milestone_id, title, week_start(작업을 배정한 주의 월요일 날짜, 미배정 시 null), est_minutes, done_criteria, status, progress_percent | 확정 |
| `AvailabilityPattern` | 온보딩 기본 패턴(평일·주말 하루 가용 시간) | user_id, weekday_minutes, weekend_minutes | 확정 |
| `WeeklyAvailability` | 주차별 가용 시간. 사용자·주차마다 한 행 | user_id, week_start, minutes, source(`pattern`/`last_week`/`user`/`chat`), confirmed | 확정 |
| `Constraint` | 고정 일정(수업·알바·팀플) | user_id, kind, (요일·시간) | 초안 |
| `ProgressEvent` | 실행 기록(이력) | task_id, status, percent, note, **reason(사용자가 직접 말한 사유)**, actual_minutes(알 때만), performed_on(한국 날짜), recorded_at(UTC), corrects_event_id | 확정(actual_minutes·corrects_event_id는 초안) |
| `ChangeProposal` | 재계획 조정안(작업 재배치만) | week_start, base_plan_version, status, reason, changes(JSON), impact(JSON) | 확정 |
| `ChangeLog` | 승인되어 반영된 변경 이력 | proposal_id, task_id, field, before, after | 확정 |
| `Conversation` / `Message` | 대화 기록과 세션 상태(학기·목표 수집, 확정 안 된 초안·제안) | user_id, role, content, ui_blocks, proposal_id, 학기·목표 초안 참조(설계안) | 초안 |
| `Memory` | 개인화 기억 | user_id, kind(`stated`/`inferred`), content, source, evidence, sample_size, status(활성/꺼짐), last_confirmed_at, scope | 초안 |
| `RewardTarget` / `RewardTransaction` | 도토리 보상 대상과 지급·회수 거래 원장 | reward_type, target_id (**UNIQUE**) / cause_event_id, minutes_delta, acorn_delta | 확정 |
| `WeeklyReview` | 주간·학기 리포트(수치 + 서술 + 근거 참조) | user_id, period, metrics(JSON), narrative, references | 초안 |

## 상태값

- `Task.status`: `todo` · `partial` · `done` · `postponed` · `skipped`
- `ChangeProposal.status`: `pending` · `approved` · `rejected`
- `Memory.kind`: `stated`(사용자가 직접 말함) · `inferred`(기록에서 추론, 사용자 확인 전까지 가설)
- `Goal.deadline = NULL` 은 "미확정"이다. 임의로 채우지 않는다.

## 대화형 학기 설정 (변경안)

- 로그인 후 학기 정보 유무와 관계없이 채팅에 진입할 수 있다. 별도 필수 온보딩 페이지를 두지 않는다.
- 최초 사용 시 현재 학기를 조회한다. 없으면 AI가 학기 이름·시작일·종료일을 대화로 수집하고, 부족하거나 모호한 정보만 추가로 질문한다.
- 학기 정보는 `semester_card`로 표시한다. 사용자가 날짜 등을 수정할 수 있으며, 명시적 확정 후 B1 서비스가 학기를 생성 또는 수정한다. 확정 전에는 실제 Semester를 생성·수정하지 않는다.
- 현재 학기는 한국 날짜 기준 종료일이 오늘과 같거나 이후인 학기 중 시작일이 가장 빠른 학기다. 유효한 학기가 있으면 재사용하고, 기간이 다른 학기와 겹치지 않는 기존 검증 규칙을 유지한다.
- 목표 달성이 실제 저장된 직후 기존 학기 정보에 변경이 있는지 묻고 다음 목표를 제안한다. 같은 학기이면 기존 `semester_id`를 재사용한다. 다른 진행 중인 목표는 그대로 유지한다. 동일 완료 이벤트로 재질문을 반복하지 않는다.
- 학기 종료 후 첫 접속 또는 대화에서 종료 여부를 확인한다. 등록된 다음 학기가 있으면 재확인하고, 없으면 새 학기 정보를 수집한다. 기존 학기·목표·작업·실행 기록은 보존하고, 미완료 목표를 자동 완료하거나 새 학기로 자동 이동하지 않는다.
- 학기 기간 수정으로 기존 작업이 범위를 벗어나면 기존 학기 수정 API의 영향 확인 및 `409` 규칙을 따른다. 목표 저장 전에 현재 학기가 확인되어야 하며, 학기 종료일을 목표 마감일로 자동 입력하지 않는다.
- 설계안: 미래 학기를 미리 등록한 경우 계획 기준일은 `max(오늘, 학기 시작일)`로 두고, 학기 기간과 겹치는 주에만 초기 작업을 배정한다. Planner의 기간 검증 및 주차 계산과 함께 반영한다.

## 목표 초안 및 확정 흐름 (변경안)

```text
학기 확인 → Goal Setting(필수 정보 수집)
          → Planner(월별 마일스톤·가까운 1~2주 작업)
          → goal_card(pending, draft_id, goals[])
          → 사용자 확정 또는 수정 요청
          → B1 검증·저장 → goal_card(saved, goal_ids) + roadmap / task_card
```

- 기존 Goal Setting과 Planner를 재사용한다. 여러 목표는 하나의 카드에서 검토하며, 기존 작업과 새 초안의 주차별 합산 부하를 함께 검증한다.
- 목표·마일스톤·작업은 확정 전 업무 테이블에 저장하지 않는다. 서버는 대화별 수집 상태와 검증된 초안(`draft_id`, 소속 학기, 내용, 상태)을 영속적으로 관리하고 카드 데이터도 메시지에 저장한다.
- 확정 버튼은 `ChatRequest.action`으로 초안을 지정한다. B2는 LLM이 승인 여부를 추정하는 대신 서버에 저장된 초안의 사용자·대화·학기·상태를 검증하고 B1에 전달한다. 수정 시 새 초안을 발급하고 이전 초안의 확정을 차단한다.
- 확정 시 현재 학기와 초안의 학기가 일치하는지, 가용 시간·기존 계획이 변경되었는지 다시 검증한다. 영향이 달라졌으면 새 초안을 제안하고 다시 확정받는다.
- 목표·마일스톤·작업은 함께 저장한다. 여러 목표 확정 시에도 일부만 저장되지 않도록 B1의 일괄 저장 트랜잭션을 사용한다(신규 서비스 계약 필요). 같은 `draft_id` 재확정은 최초 성공 결과를 반환하고 중복 생성하지 않는다. 실제 저장 성공 후에만 `saved`를 표시한다.
- 사용자가 명확하게 말한 주간 가용 시간은 해당 `week_start`에 `source=chat`으로 기록한다. 최초 기본 패턴 및 주간 제안값 규칙과 기존 계획 변경 승인 규칙은 유지한다. 목표 초안 거절은 사용자가 알려준 가용 시간까지 취소하지 않는다.
- 목표 우선순위는 MVP에서 계획 생성·카드 표시용 참고 정보로만 사용한다. Goal 저장 필드로 추가하는 것은 후속 합의 사항이다.
- 학기·목표 카드의 정확한 요청·응답 형식은 `api-spec.md`, 초안 영속 저장 구조는 `data-model.md`에서 정의한다. 변경안은 F·B1·B2 합의 후 확정한다.

## 구조 (목표 → 월별 결과물 → 가까운 작업)

먼 미래는 월별 방향과 결과물만, **가까운 1~2주만 구체적 작업으로 분해**한다. 작업마다 예상 시간과 **완료 기준**을 둔다(완료 판정·보상의 근거).

## 부하(Load) 계산 규칙 (`planning_service`)

- 남은 시간 = Σ `est_minutes × (100 − progress_percent) / 100`. 조회한 주에 배정된 작업(`Task.week_start`가 조회한 `week_start`와 일치) 중 상태가 `todo` 또는 `partial`인 작업만 합산한다. 다른 주의 작업과 주 미배정 작업(`week_start = null`)은 제외한다.
- 남은 시간 합계는 마지막에 한 번만 올림해 정수 분으로 쓴다.
- 사용 가능 시간 = `floor(available_minutes × (1 − 여유 비율))`. 여유 비율은 서버 설정값 하나(MVP 20%)다. 해당 주의 `WeeklyAvailability` 행을 사용하고, 행이 없으면 지난주 확정값 → 기본 패턴 합계 순으로 제안값(`confirmed=false`)을 만든다.
- 배정 한도 초과 = `max(0, 남은 시간 − 사용 가능 시간)`, 가용 시간 초과 = `max(0, 남은 시간 − available_minutes)`
- 부하 상태: `within`(배정 한도 이하) · `using_buffer`(배정 한도 초과, 가용 시간 이하) · `needs_adjustment`(가용 시간 초과)
- 지난주 값도 기본 패턴도 없으면 **검증 불가(None)** 로 표시하고, 정확한 충돌 검증이 불가능함을 사용자에게 알린다.
- 시간표가 없어도 사용할 수 있다(가용 시간을 대략 묻는 방식).

## 재계획 흐름 (핵심)

```
가용 시간 변화 → WeeklyAvailability 즉시 갱신 (source=chat, [실행 취소] 제공)
조정안 생성      → pending 저장 + base_plan_version + impact 계산 (current / after_proposal)
                   ※ 이 시점에는 작업 배정을 바꾸지 않는다
사용자 승인      → plan_version 확인 → 작업 변경 + ChangeLog + plan_version 증가 + status=approved (단일 트랜잭션)
                   → 버전이 다르면 409, 같은 승인 재전송은 최초 결과 반환
거절             → status=rejected, 작업 배정 유지 (기록한 실적·가용 시간은 유지)
```

`changes[].action`: `postpone`(작업 상태를 postponed로, `week_start`는 null로) · `set_minutes`(예상 시간 변경, `new_est_minutes` 필요) · `assign_week`(지정한 주에 배정, `week_start` 필요. 미룬 작업은 진행률에 따라 `todo`/`partial`로 복귀). 우선순위·범위·기한 변경 등은 합의 후 추가한다(`docs/open-decisions.md`).

## 기억 (Memory)

- **두 층:** 사용자가 명시한 선호(출처와 함께 저장) / 기록에서 추론한 패턴(표본·근거·불확실성을 함께 저장, 반영 전 확인).
- 각 기억은 근거·최종 확인 시점·적용 범위를 관리하고, 사용자가 확인·수정·끄기·삭제할 수 있다.
- 개인화 후보: 작업 유형별 예상 시간 보정, 잘 되는 시간대(근거 있을 때), 적정 작업 길이, 반복되는 일정 부담·미루기 경향, 선호하는 재계획 방식.

## 컨텍스트 경계

- B2(agents)는 `services/` 함수만 호출한다. 모델·세션을 직접 import해 쓰지 않는다.
- 다른 사용자의 데이터는 존재 여부도 드러내지 않고 404로 응답한다.
- 컨텍스트 간 참조는 ID 기반 또는 서비스 함수 호출로만 한다.
