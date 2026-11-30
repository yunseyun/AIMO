# 도메인 설계

실제 구현 진행 현황은 `docs/roadmap.md`가 기준이다. 아래 표의 "상태"는 설계 성숙도: **확정**(구조 합의됨, 이대로 구현) / **초안**(구현 전 합의 필요).
엔티티별 저장 필드, 참조 관계, `null`의 의미는 [데이터 모델 명세](./data-model.md)를 기준으로 한다. 아래 엔티티 표는 설계 상태를 요약하며, 부하 계산·재계획 승인·기억 활용 규칙은 이 문서에서 관리한다.

## 엔티티

| 엔티티 | 설명 | 주요 필드 | 상태 |
|---|---|---|---|
| `User` | 사용자 (Supabase 인증 ID와 연결) | name, (auth id), plan_version | 확정(최소) |
| `Semester` | 학기 기간 | user_id, name, start_date, end_date | 초안 |
| `Goal` | 학기 목표 | user_id, semester_id, title, description, completion_criteria, deadline(NULL=미확정), status | 확정(semester_id는 초안) |
| `Milestone` | 월별 중간 결과물 | goal_id, title, month_index, status | 확정 |
| `Task` | 가까운 실행 작업 | goal_id, milestone_id, title, week_start(작업을 배정한 주의 월요일 날짜, 미배정 시 null), est_minutes, done_criteria, status, progress_percent | 확정 |
| `AvailabilityPattern` | 온보딩 기본 패턴(평일·주말 하루 가용 시간) | user_id, weekday_minutes, weekend_minutes | 확정 |
| `WeeklyAvailability` | 주차별 가용 시간. 사용자·주차마다 한 행 | user_id, week_start, minutes, source(`pattern`/`last_week`/`user`/`chat`), confirmed | 확정 |
| `Constraint` | 고정 일정(수업·알바·팀플) | user_id, kind, (요일·시간) | 초안 |
| `ProgressEvent` | 실행 기록(이력) | task_id, status, percent, note, **reason(사용자가 직접 말한 사유)**, actual_minutes(알 때만), performed_on(한국 날짜), recorded_at(UTC), corrects_event_id | 확정(actual_minutes·corrects_event_id는 초안) |
| `ChangeProposal` | 재계획 조정안(작업 재배치만) | week_start, base_plan_version, status, reason, changes(JSON), impact(JSON) | 확정 |
| `ChangeLog` | 승인되어 반영된 변경 이력 | proposal_id, task_id, field, before, after | 확정 |
| `Conversation` / `Message` | 대화 기록과 세션 상태(무엇을 가리켰는지, 확정 안 된 제안) | user_id, role, content, ui_blocks, proposal_id | 초안 |
| `Memory` | 개인화 기억 | user_id, kind(`stated`/`inferred`), content, source, evidence, sample_size, status(활성/꺼짐), last_confirmed_at, scope | 초안 |
| `RewardTarget` / `RewardTransaction` | 도토리 보상 대상과 지급·회수 거래 원장 | reward_type, target_id (**UNIQUE**) / cause_event_id, minutes_delta, acorn_delta | 확정 |
| `WeeklyReview` | 주간·학기 리포트(수치 + 서술 + 근거 참조) | user_id, period, metrics(JSON), narrative, references | 초안 |

## 상태값

- `Task.status`: `todo` · `partial` · `done` · `postponed` · `skipped`
- `ChangeProposal.status`: `pending` · `approved` · `rejected`
- `Memory.kind`: `stated`(사용자가 직접 말함) · `inferred`(기록에서 추론, 사용자 확인 전까지 가설)
- `Goal.deadline = NULL` 은 "미확정"이다. 임의로 채우지 않는다.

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
