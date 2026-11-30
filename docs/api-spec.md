# AIMO API 계약

프론트(F)·서비스 백엔드(B1)·AI 백엔드(B2)가 공유하는 API 형식의 기준 문서. **형식을 바꾸면 이 문서를 같은 PR에서 수정**한다.
Swagger: `{API_URL}/docs`

- **상태 열:** `확정` = 형식이 합의된 설계(예시 포함, 이 형식대로 구현한다) / `초안` = 설계 제안, 구현 전 F·B1·B2 합의 필요.
- 실제 구현 진행 현황은 `docs/roadmap.md`.

## 공통

- **인증:** `Authorization: Bearer <Supabase JWT>`. 실패 시 `401`. 
- **형식:** JSON, UTF-8. 시간 길이는 분(minute) 정수, 날짜는 ISO 8601.
- **에러:** `{"detail": "메시지"}` — `401`(인증 실패) · `404`(없음/다른 유저 데이터) · `409`(이미 처리됨) · `422`(입력 오류)
- **승인 원칙:** 목표·마감·우선순위·일정 재배치는 조정안(`/proposals`)으로 만들고, 승인(`/approve`) 전에는 데이터가 바뀌지 않는다.

## 상태 값

- `Task.status`: `todo` · `partial` · `done` · `postponed` · `skipped`
- `Proposal.status`: `pending` · `approved` · `rejected`
- `Memory.kind`: `stated` · `inferred` (초안)
- `mascot.state`: `greet` · `goal_setting` · `thinking` · `idea` · `together` · `recorded` · `progress` · `confused` · `alert` · `adjust` · `support` · `rest` · `milestone` · `goal_done` · `review` · `comeback` · `reward` · `fed` · `idle` · `error` · `goodnight` (초안, 상황별 의미와 포즈는 `docs/character-guide.md`)

## 엔드포인트

### 시스템

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/health` | 서버 상태 `{"status":"ok"}` | F, 배포 헬스체크 | 확정 |
| POST | `/dev/seed` | 개발·테스트용 고정 시나리오 데이터로 초기화 (**운영 비활성**) | 개발 | 확정 |

### 사용자 · 학기

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/me` | 현재 사용자 정보 | F | 초안 |
| POST | `/semesters` | 학기 기간 설정 `{name, start_date, end_date}` | F | 초안 |
| GET | `/semesters/current` | 현재 학기 | F, B2 | 초안 |

### 목표 · 로드맵

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| POST | `/goals` | 목표 + 마일스톤 + 작업 저장 (AI 초안 JSON 그대로) | B2 → B1 | 확정 |
| GET | `/goals` | 목표 목록 | F | 확정 |
| GET | `/goals/{id}` | 목표 단건 | F | 확정 |
| GET | `/goals/{id}/roadmap` | 마일스톤별 작업 포함 로드맵 | F | 확정 |
| PATCH | `/goals/{id}` | 목표 수정 (마감·우선순위 등 중요 변경은 조정안 경유) | F, B2 | 초안 |

### 작업 · 실행 기록

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/tasks?status=` | 작업 목록 (이번 주 작업 위젯) | F, B2 | 확정 |
| POST | `/tasks/{id}/progress` | 실행 기록: `done` · `partial` · `postponed` · `skipped` | B2, F | 확정 |
| GET | `/tasks/{id}/progress` | 작업의 실행 기록 이력 | F, B2 | 초안 |

### 일정 · 가용 시간

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/load` | 남은 작업량 vs 가용 시간 (코드 계산) | F, B2 | 확정 |
| PUT | `/availability` | 주간 가용 시간 설정 | F, B2 | 확정 |
| GET/POST/PATCH/DELETE | `/constraints` | 고정 일정(수업·알바·팀플) 관리 | F, B2 | 초안 |
| GET | `/calendar?view=week&start=` | 주/월 단위 시간 배치 (CalendarView용) | F | 초안 |

### 재계획

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| POST | `/proposals` | 조정안 생성 (`pending`, 영향 `impact` 계산 포함) | B2 | 확정 |
| GET | `/proposals/{id}` | 조정안 조회 (ReplanCard 렌더링용) | F | 확정 |
| POST | `/proposals/{id}/approve` | 승인 → 작업·가용 시간 실제 반영 + 변경 이력 | F | 확정 |
| POST | `/proposals/{id}/reject` | 거절 | F | 확정 |
| GET | `/proposals/{id}/logs` | 변경 이력 조회 | F | 확정 |

### 채팅 · 대화

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| POST | `/chat` | 메시지 전송, 스트리밍 응답 (아래 초안) | F ↔ B2 | 초안 |
| GET | `/conversations` | 대화 목록 | F | 초안 |
| GET | `/conversations/{id}/messages` | 대화 기록 | F | 초안 |

### 기억

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/memories` | 기억 목록 (진술/추론 구분, 근거 포함) | F, B2 | 초안 |
| PATCH | `/memories/{id}` | 내용 수정 / 끄기(`status`) | F | 초안 |
| POST | `/memories/{id}/confirm` | 추론된 기억을 사용자가 확인·채택 | F | 초안 |
| DELETE | `/memories/{id}` | 삭제 | F | 초안 |

### 회고 · 보상

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/reviews/weekly?week=` | 주간 리포트 (근거 수치 + 서술) | F | 초안 |
| POST | `/reviews/weekly` | 주간 리포트 생성 (코드가 수치 계산 → B2가 서술) | B2 | 초안 |
| GET | `/rewards` | 도토리 잔액과 지급 이력 | F | 초안 |

## 요청/응답 예시 (확정된 API)

### POST /goals (B2가 보내는 형식)
```json
{
  "title": "포트폴리오 프로젝트 완성",
  "description": "이번 학기 안에 시연 가능한 프로젝트를 완성한다",
  "completion_criteria": "시연 가능한 데모 + 소개 자료",
  "deadline": null,
  "milestones": [{"title": "주제·범위 확정", "month_index": 1}],
  "tasks": [{"title": "주제 후보 3개 정리", "est_minutes": 60, "milestone_index": 0, "done_criteria": "후보 3개와 장단점 메모"}]
}
```
- `deadline: null` 은 미확정. `milestone_index`는 `milestones` 배열의 인덱스(범위 밖이면 422).

### GET /goals/{id}/roadmap
```json
{
  "goal": {"id": 1, "title": "...", "description": "...", "completion_criteria": "...", "deadline": null, "status": "active"},
  "milestones": [{"id": 1, "title": "주제·범위 확정", "month_index": 1, "status": "todo",
                  "tasks": [{"id": 1, "goal_id": 1, "milestone_id": 1, "title": "...", "est_minutes": 60,
                             "done_criteria": "...", "status": "todo", "progress_percent": 0}]}],
  "unassigned_tasks": []
}
```

### POST /tasks/{id}/progress
```json
{"status": "partial", "percent": 50, "note": "조사 절반 함", "reason": ""}
```
- `percent` 생략 시 `partial`=50, `done`=100. `postponed`·`skipped`는 진행률 유지. `reason`에는 사용자가 직접 말한 사유를 그대로 저장한다.
- 응답: `{"task": {...}, "event_id": 5}`

### GET /load
```json
{"available_minutes": 480, "usable_minutes": 384, "remaining_minutes": 300, "overload_minutes": 0, "feasible": true}
```
- 가용 시간을 모르면 `available_minutes`·`usable_minutes`·`overload_minutes`·`feasible`이 `null`(검증 불가).

### POST /proposals
```json
{
  "reason": "이번 주 팀플로 가용 시간이 4시간으로 줄었어요",
  "new_available_minutes": 240,
  "changes": [{"task_id": 3, "action": "postpone"}]
}
```
- `changes[].action`: `postpone` | `set_minutes`(+`new_est_minutes` 필수, 없으면 422)
- 응답 `impact`는 세 가지 부하 계산을 담는다:
```json
{
  "current":                   {"available_minutes": 480, "usable_minutes": 384, "remaining_minutes": 255, "overload_minutes": 0,  "feasible": true},
  "after_availability_change": {"available_minutes": 240, "usable_minutes": 192, "remaining_minutes": 255, "overload_minutes": 63, "feasible": false},
  "after_proposal":            {"available_minutes": 240, "usable_minutes": 192, "remaining_minutes": 105, "overload_minutes": 0,  "feasible": true}
}
```
- **승인 전에는 작업/가용 시간이 바뀌지 않는다.** 승인 시 변경과 `ChangeLog`가 한 트랜잭션으로 반영된다.
- 이미 처리된(approved/rejected) 조정안을 다시 승인/거절하면 `409`.

### GET /proposals/{id}/logs
```json
[{"id": 1, "proposal_id": 1, "task_id": 3, "field": "status", "before": "todo", "after": "postponed"},
 {"id": 2, "proposal_id": 1, "task_id": null, "field": "available_minutes", "before": "480", "after": "240"}]
```

## 초안: POST /chat

```jsonc
// 요청
{"conversation_id": null, "message": "오늘 조사 절반 했어. 이번 주는 팀플 때문에 시간이 없어."}

// 응답: text/event-stream
event: delta   data: {"text": "조사 절반 기록해둘게. "}
event: ui      data: {"type": "replan_card", "ref": {"proposal_id": 12}}   // 프론트는 ref로 서버 검증 데이터를 조회해 렌더링
event: mascot  data: {"state": "progress"}   // 캐릭터 상태 키. 포즈 매핑은 프론트가 담당
event: done    data: {"conversation_id": 7, "message_id": 31}
event: error   data: {"detail": "..."}
```
- `ui.type` 후보: `goal_card` · `roadmap` · `task_card` · `replan_card` · `memory_panel` · `review_panel` · `calendar_view` (아키텍처의 UI 컴포넌트와 1:1).
- 카드에 들어가는 실제 데이터는 응답에 싣지 않고 `ref`의 ID로 조회한다(채팅·카드·로드맵이 같은 데이터를 참조).
- `mascot` 이벤트는 상태가 바뀌는 순간에만 보내고 응답당 최대 1번이다. 기록·지급 같은 도구 호출이 성공한 뒤에만 보내며, 키 목록은 위 `mascot.state`를 따른다. 대기(`thinking`)·빈 화면(`idle`)·오류(`error`)처럼 프론트가 스스로 아는 상태는 서버가 보내지 않는다.
- 정확한 이벤트 형식은 F·B2가 구현 전에 합의하고 이 문서를 갱신한다.
