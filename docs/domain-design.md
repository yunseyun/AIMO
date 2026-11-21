# 도메인 설계

실제 구현 진행 현황은 `docs/roadmap.md`가 기준이다. 아래 표의 "상태"는 설계 성숙도: **확정**(구조 합의됨, 이대로 구현) / **초안**(구현 전 합의 필요).

## 엔티티

| 엔티티 | 설명 | 주요 필드 | 상태 |
|---|---|---|---|
| `User` | 사용자 (Supabase 인증 ID와 연결) | name, (auth id) | 확정(최소) |
| `Semester` | 학기 기간 | user_id, name, start_date, end_date | 초안 |
| `Goal` | 학기 목표 | user_id, semester_id, title, description, completion_criteria, deadline(NULL=미확정), status | 확정(semester_id는 초안) |
| `Milestone` | 월별 중간 결과물 | goal_id, title, month_index, status | 확정 |
| `Task` | 가까운 실행 작업 | goal_id, milestone_id, title, est_minutes, done_criteria, status, progress_percent | 확정 |
| `Constraint` | 일정 제약. **고정 일정**(수업·알바·팀플)과 **주간 가용 시간**. 가장 최근 가용 시간 행이 현재 값 | user_id, kind, available_minutes, buffer_ratio, (고정 일정: 요일·시간) | 확정(가용 시간) · 초안(고정 일정) |
| `ProgressEvent` | 실행 기록(이력) | task_id, status, percent, note, **reason(사용자가 직접 말한 사유)**, actual_minutes(알 때만) | 확정(actual_minutes는 초안) |
| `ChangeProposal` | 재계획 조정안 | status, reason, changes(JSON), new_available_minutes, impact(JSON) | 확정 |
| `ChangeLog` | 승인되어 반영된 변경 이력 | proposal_id, task_id, field, before, after | 확정 |
| `Conversation` / `Message` | 대화 기록과 세션 상태(무엇을 가리켰는지, 확정 안 된 제안) | user_id, role, content, ui_blocks, proposal_id | 초안 |
| `Memory` | 개인화 기억 | user_id, kind(`stated`/`inferred`), content, source, evidence, sample_size, status(활성/꺼짐), last_confirmed_at, scope | 초안 |
| `Reward` | 도토리 지급 이벤트 | user_id, reason, task_id/milestone_id, amount, **idempotency key** | 초안 |
| `WeeklyReview` | 주간·학기 리포트(수치 + 서술 + 근거 참조) | user_id, period, metrics(JSON), narrative, references | 초안 |

## 상태값

- `Task.status`: `todo` · `partial` · `done` · `postponed` · `skipped`
- `ChangeProposal.status`: `pending` · `approved` · `rejected`
- `Memory.kind`: `stated`(사용자가 직접 말함) · `inferred`(기록에서 추론, 사용자 확인 전까지 가설)
- `Goal.deadline = NULL` 은 "미확정"이다. 임의로 채우지 않는다.

## 구조 (목표 → 월별 결과물 → 가까운 작업)

먼 미래는 월별 방향과 결과물만, **가까운 1~2주만 구체적 작업으로 분해**한다. 작업마다 예상 시간과 **완료 기준**을 둔다(완료 판정·보상의 근거).

## 부하(Load) 계산 규칙 (`planning_service`)

- 남은 시간 = Σ `est_minutes × (100 − progress_percent) / 100` (대상: `todo`·`partial` 작업)
- 사용 가능 시간 = `available_minutes × (1 − buffer_ratio)`
- 초과 = `max(0, 남은 시간 − 사용 가능 시간)`
- 가용 시간을 모르면 **검증 불가(None)** 로 표시하고, 정확한 충돌 검증이 불가능함을 사용자에게 알린다.
- 시간표가 없어도 사용할 수 있다(가용 시간을 대략 묻는 방식).

## 재계획 흐름 (핵심)

```
조정안 생성  → pending 저장 + impact 계산 (current / after_availability_change / after_proposal)
               ※ 이 시점에는 Task·Constraint를 바꾸지 않는다
사용자 승인  → 작업 변경 + ChangeLog + 가용 시간 갱신 + status=approved (단일 트랜잭션)
               → 이미 처리된 조정안은 409
거절         → status=rejected, 계획 변경 없음
```

`changes[].action`: `postpone`(작업 상태를 postponed로) · `set_minutes`(예상 시간 변경, `new_est_minutes` 필요). 우선순위·범위·기한 변경 등은 합의 후 추가한다(`docs/open-decisions.md`).

## 기억 (Memory)

- **두 층:** 사용자가 명시한 선호(출처와 함께 저장) / 기록에서 추론한 패턴(표본·근거·불확실성을 함께 저장, 반영 전 확인).
- 각 기억은 근거·최종 확인 시점·적용 범위를 관리하고, 사용자가 확인·수정·끄기·삭제할 수 있다.
- 개인화 후보: 작업 유형별 예상 시간 보정, 잘 되는 시간대(근거 있을 때), 적정 작업 길이, 반복되는 일정 부담·미루기 경향, 선호하는 재계획 방식.

## 컨텍스트 경계

- B2(agents)는 `services/` 함수만 호출한다. 모델·세션을 직접 import해 쓰지 않는다.
- 다른 사용자의 데이터는 존재 여부도 드러내지 않고 404로 응답한다.
- 컨텍스트 간 참조는 ID 기반 또는 서비스 함수 호출로만 한다.
