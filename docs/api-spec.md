# AIMO API 계약

프론트(F)·서비스 백엔드(B1)·AI 백엔드(B2)가 공유하는 API 형식의 기준 문서. **형식을 바꾸면 이 문서를 같은 PR에서 수정**한다.
Swagger: `{API_URL}/docs`

- **상태 열:** `확정` = 형식이 합의된 설계(예시 포함, 이 형식대로 구현한다) / `초안` = 설계 제안, 구현 전 F·B1·B2 합의 필요.
- 실제 구현 진행 현황은 `docs/roadmap.md`.
- 대화형 학기 설정·목표 초안 카드·확정 action·초안 상태 조회는 2026-12-14 온보딩 변경안이다. 아래에서 초안으로 표시한 계약은 아직 구현된 API가 아니며 F·B1·B2 합의 후 확정한다. 기존 확정 API는 유지한다.

## 공통

- **인증** — `Authorization: Bearer <Supabase JWT>`를 사용한다. B1은 인증 정보에서 사용자를 확인한다. 다른 사용자의 리소스 ID를 보내면 `404`를 반환한다.
- **데이터 형식** — 요청·응답은 UTF-8 JSON을 사용한다. 시간 길이는 정수 분으로 표현한다.
- **ID와 날짜(초안)** — 사용자 ID는 UUID 문자열, 목표·마일스톤·작업·실행 기록·조정안·대화·메시지 ID는 정수다. 온보딩 `draft_id`는 서버가 발급하는 불투명 문자열이다(초안). 날짜는 `YYYY-MM-DD`, 발생 시각은 UTC의 ISO 8601 문자열(예: `2026-11-23T05:30:00Z`)로 반환한다. MVP에서 “이번 주”, “어제”는 한국 시간(`Asia/Seoul`)으로 해석한다.
- **주 기준(초안)** — `week_start`는 해당 주의 월요일 날짜다. 주간 조회에서 생략하면 이번 주 월요일을 사용한다. 작업 데이터의 `week_start: null`은 주 미배정이다. 월요일이 아닌 날짜를 `week_start`로 보내면 `422`를 반환한다.
- **생략과 null(초안)** — `PATCH`에서 생략한 필드는 기존 값을 유지한다. 명시적인 `null`은 비우기를 허용한 필드에서만 받는다. 예를 들어 `deadline: null`은 마감 미정이고, `available_minutes: 0`은 가용 시간이 실제로 0분이라는 뜻이다.
- **성공 응답(초안)** — 단건 조회·수정·승인·거절은 `200`과 JSON 객체, 목록 조회는 `200`과 JSON 배열을 반환한다. 목록이 비어 있으면 `[]`다. 생성은 `201`과 생성 결과를 반환한다. 본문 없는 삭제 성공은 `204`다. 로드맵·부하처럼 여러 값을 묶어 주는 조회는 각 절에 정의한 객체를 반환한다.
- **오류** — `{"detail":"메시지"}` 형식을 사용한다. 입력 검증 오류(`422`)도 같은 형식이며, 메시지에 문제 필드 위치를 함께 적는다(예: `{"detail":"입력 값이 올바르지 않습니다. (tasks.0.week_start: week_start는 월요일 날짜여야 합니다.)"}`). 인증 실패는 `401`, 리소스 없음 또는 다른 사용자 소유는 `404`, 이미 처리한 요청이나 현재 상태와 충돌하는 요청은 `409`, 필드 값·날짜·참조 형식 오류는 `422`다. 예외로 학기 수정의 범위 충돌 `409`만 `detail`과 함께 영향받는 항목 `affected`를 반환한다([학기 수정](#patch-semestersid-초안) 참고).
- **승인 경계** — B2는 목표 초안을 먼저 보여주고 사용자가 확정한 뒤 B1의 목표 저장 기능을 호출한다. 대화형 온보딩 변경안에서는 학기도 `semester_card` 확정 후에만 생성·수정하고, `goal_card` 확정은 초안 ID를 기준으로 B1의 일괄 저장 서비스를 호출한다. 기존 단건 `POST /goals` 계약은 유지한다. 기존 계획의 재배치는 조정안을 먼저 생성하고 승인 후 반영한다. 사용자가 분명하게 보고한 작업 실적과 이번 주 가용 시간은 실행 기록 API와 `PUT /availability`로 바로 저장하고 [실행 취소]를 제공한다. 조정안에는 작업 재배치만 담는다(`docs/AIMO-S03-policy.md` 9번).

## 상태 값

- `OnboardingDraft.status`(초안): `pending` · `saved` · `superseded` · `rejected`

- `Task.status`: `todo` · `partial` · `done` · `postponed` · `skipped`
- `Proposal.status`: `pending` · `approved` · `rejected` · `reverted`(승인 후 되돌리기)
- `Memory.kind`: `stated` · `inferred` (초안)
- `mascot.state`: `greet` · `goal_setting` · `thinking` · `idea` · `together` · `recorded` · `progress` · `confused` · `alert` · `adjust` · `support` · `rest` · `milestone` · `goal_done` · `review` · `comeback` · `reward` · `fed` · `idle` · `error` · `goodnight` (상황별 의미와 포즈는 `docs/character-guide.md`)

## 엔드포인트

### 시스템

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/health` | 서버 상태 `{"status":"ok"}` | F, 배포 헬스체크 | 확정 |
| POST | `/dev/seed` | 개발·테스트용 고정 시나리오 데이터로 초기화 (**운영 비활성**). 인증한 사용자의 데이터만 지우고 다시 만든다. `ENABLE_DEV_ROUTES=true`일 때만 경로가 생긴다. 응답 `200` `{week_start, semester_id, goal_id, task_ids:{제목:ID}, memory_id}` | 개발 | 확정 |

### 사용자 · 학기

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/me` | 현재 사용자 정보 `{"id":"8f14e45f-…","name":null}`. `id`는 Supabase 사용자 UUID, `name`은 아직 설정하지 않았으면 `null`. 첫 인증 요청 때 사용자 행을 만든다 | F | 초안 |
| POST | `/semesters` | 학기 기간 설정 `{name, start_date, end_date}`. 기존 학기와 기간이 겹치면 `409`. 채팅 확정에서는 B1 서비스를 재사용한다. | F, B2 → B1 | 초안 |
| GET | `/semesters` | 내 학기 목록(시작일 최신순). 지난 학기 리포트를 볼 때 `semester_id`를 고르는 용도. 학기가 없으면 `[]` | F | 구현 |
| GET | `/semesters/current` | 현재 학기(종료일이 오늘과 같거나 이후인 학기 중 시작일이 가장 빠른 학기). 없으면 `404` | F, B2 | 초안 |
| PATCH | `/semesters/{id}` | 설정 화면 또는 채팅 확정으로 학기 수정. `{name?, start_date?, end_date?}` 중 보낸 필드만 수정한다. 아래 [학기 수정](#patch-semestersid-초안) 참고 | F, B2 → B1 | 초안 |

### 목표 · 로드맵

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| POST | `/goals` | 사용자가 확정한 학기 목표·월별 마일스톤·가까운 1~2주의 작업을 함께 저장한다. | B2 → B1 | 확정 |
| GET | `/goals` | 내 목표 목록을 반환한다. 보관한 목표는 제외한다. `?archived=true`면 보관한 목표만 반환한다(보관함, 초안). | F | 확정 |
| GET | `/goals/{id}` | 목표와 소속 학기, 달성 기준을 반환한다. | F | 확정 |
| GET | `/goals/{id}/roadmap` | 목표, 월별 마일스톤, 각 마일스톤의 작업, 마일스톤 미연결 작업을 반환한다. 보관한 마일스톤·작업은 제외하고, `?include_archived=true`면 함께 반환한다(초안). | F | 확정 |
| PATCH | `/goals/{id}` | `{title?, description?, completion_criteria?}` 중 보낸 필드만 수정한다. 목표의 의미나 달성 기준을 바꾸는 수정은 사용자 확인 후 요청한다. 마감·우선순위 변경은 이 경로에서 받지 않는다. | F, B2 | 초안 |
| POST | `/goals/{id}/milestones` | 월별 결과물을 추가한다. 요청은 `{title, month_index, completion_criteria}`다. | F, B2 | 초안 |
| PATCH | `/milestones/{id}` | `{title?, month_index?, completion_criteria?}` 중 보낸 필드를 수정한다. 중요한 단계 변경은 사용자 확인 후 요청한다. | F, B2 | 초안 |
| POST | `/goals/{id}/tasks` | 가까운 1~2주 작업을 이후 대화에서 추가한다. 요청은 `{title, est_minutes, done_criteria, milestone_id?, week_start?}`다. | F, B2 | 초안 |
| GET | `/tasks/{id}` | 실행 카드에 표시할 작업 한 건을 반환한다. | F, B2 | 초안 |
| PATCH | `/tasks/{id}` | `{title?, done_criteria?}`를 수정한다. 이미 기록한 실적은 실행 기록 정정 절차로 처리한다. | F, B2 | 초안 |
| POST | `/milestones/{id}/complete` | 사용자가 월별 결과물 완성을 확인하면 달성을 기록한다. | F, B2 | 초안 |
| POST | `/goals/{id}/complete` | 사용자가 학기 최종 결과물 완성을 확인하면 달성을 기록한다. | F, B2 | 초안 |

- 개별 마일스톤·작업 생성은 `201`, 수정·달성 확인은 `200`과 해당 리소스를 반환한다.
- 마일스톤 응답 객체는 `{"id","goal_id","title","month_index","completion_criteria","status","completed_at","archived_at"}`다. 수정(`PATCH`)은 보낸 필드만 바꾸고, 표에 없는 필드(예: 목표의 `deadline`·`status`)를 보내면 `422`다. 목표의 `title`, 마일스톤의 `title`·`month_index`·`completion_criteria`는 `null`로 비울 수 없다.
- 없거나 다른 사용자의 목표·마일스톤이면 `404` (`{"detail":"목표를 찾을 수 없습니다."}` / `{"detail":"마일스톤을 찾을 수 없습니다."}`).
- 달성 확인 요청의 본문은 `{}`다. 이미 달성한 항목을 다시 확인해도 달성 기록과 보상은 중복 생성하지 않는다.
- 달성 확인은 상태를 `done`으로 바꾸고 달성 시각 `completed_at`(UTC)을 기록한다. 응답은 해당 목표·마일스톤 객체다. 이미 달성한 항목을 다시 확인하면 처음 기록한 `completed_at` 그대로 `200`을 반환한다.
- 목표·마일스톤 응답 객체에는 `completed_at`이 들어간다. 달성 전이면 `null`이다. 목표 `status`는 `active`·`done`, 마일스톤 `status`는 `todo`·`done`이다.
- 마일스톤을 달성해도 목표 상태는 바뀌지 않는다. 목표 달성은 사용자가 따로 확인한다.
- 하위 작업을 모두 완료하면 상위 결과물의 완성 여부를 사용자에게 확인한다. 예를 들어 자료 조사 작업이 모두 끝나도 발표 자료 자체가 완성됐는지는 별도로 확인한다.
- 목표·마일스톤·작업은 바로 지우지 않고 **보관(archive)** 한 뒤 복원할 수 있게 한다. 경로와 하위 항목 범위는 아래 [보관·복원](#목표마일스톤작업-보관복원-초안)을 따른다.

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| POST | `/goals/{id}/archive` | 목표와 하위 마일스톤·작업을 함께 보관한다. | F | 초안 |
| POST | `/goals/{id}/restore` | 보관한 목표와 함께 보관된 하위 항목을 복원한다. | F | 초안 |
| POST | `/milestones/{id}/archive` | 마일스톤과 소속 작업을 함께 보관한다. | F | 초안 |
| POST | `/milestones/{id}/restore` | 보관한 마일스톤과 함께 보관된 작업을 복원한다. | F | 초안 |
| POST | `/tasks/{id}/archive` | 작업 한 건을 보관한다. | F, B2 | 초안 |
| POST | `/tasks/{id}/restore` | 보관한 작업을 복원한다. | F, B2 | 초안 |

### 목표·마일스톤·작업 보관·복원 (초안)

- 보관은 데이터를 지우지 않고 숨기는 동작이다. 보관한 항목은 목록·로드맵·주간 작업·부하 계산에서 제외하고, 실행 기록과 변경 이력은 보존한다. 단건 조회(`GET /goals/{id}`, `GET /tasks/{id}`)와 실행 이력 조회는 보관 후에도 된다.
- 상위 항목을 보관하면 아직 보관하지 않은 하위 항목도 함께 보관하고, 복원하면 **그때 함께 보관된** 하위 항목만 복원한다. 이전에 따로 보관한 항목은 그대로 둔다.
- 상위 목표나 마일스톤이 보관된 상태에서 하위 마일스톤·작업만 복원하면 `409` `{"detail":"상위 목표나 마일스톤이 보관돼 있어요. 상위 항목을 먼저 복원해 주세요."}`.

- 보관 대상과 하위 항목에 미치는 영향(마일스톤 수, 작업 수, 이번 주 작업 포함 여부)을 먼저 보여주고 사용자 확인 후 요청한다.
- 작업 보관은 채팅 내 보관 확정 버튼과 자연어 대화를 통한 요청 및 승인을 모두 지원한다.
  - 버튼 방식: 보관 대상과 영향을 확인한 뒤 사용자가 보관 확정 버튼을 누르면 실행한다.
  - 자연어 방식: 사용자가 채팅으로 보관을 요청하면 AI가 대상과 영향을 확인하고, 사용자의 명확한 자연어 승인 후 실행한다.
- 보관 대상이나 사용자의 의사가 불명확하면 확인 질문을 하고, 확인 전에는 실제 데이터를 변경하지 않는다.
- 프론트 버튼 방식과 AI 자연어 방식은 동일한 `archive_service`의 비즈니스 로직을 사용한다.
- 보관 성공 후 실제 작업 조회 결과를 기준으로 채팅, 작업 목록, 로드맵 및 부하 정보를 갱신한다.
- `archived_at`은 보관 실행 시 서비스 백엔드가 기록하며 AI가 직접 생성하거나 수정하지 않는다.
- 주에 배정된 할 일(`todo`·`partial`)이 보관·복원되면 부하가 바뀌므로 계획 버전을 올린다. 그 전에 만든 조정안은 승인 시 `409`가 된다.
- 요청 본문은 `{}`이고 성공하면 `200`과 해당 리소스를 반환한다. 이미 보관한 항목을 다시 보관하거나 보관하지 않은 항목을 복원하면 현재 상태를 `200`으로 반환한다.
- 목표·마일스톤·작업 응답에는 `archived_at`(보관하지 않았으면 `null`)이 들어간다. 서버는 함께 보관한 묶음을 `archive_group_id`로 저장하고 응답에 노출하지 않는다.
- 보관함 조회(MVP): 보관한 목표는 `GET /goals?archived=true`, 보관한 마일스톤·작업은 `GET /goals/{id}/roadmap?include_archived=true`로 본다.
- 이미 지급한 도토리는 회수하지 않는다. 보관은 완료 취소가 아니기 때문이다. 복원해도 `RewardTarget` 유니크 제약으로 다시 지급되지 않는다.
- 보관한 작업에 실행 기록·정정·실행 취소를 보내거나, 보관한 작업을 대상으로 조정안을 생성·승인·되돌리면 `409` `{"detail":"보관한 작업이에요. 먼저 복원해 주세요."}`를 반환한다.
- 보관한 목표에 마일스톤·작업을 추가하거나 보관한 마일스톤에 작업을 연결하면 `409`다.

### 작업 · 실행 기록

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/tasks?week_start=&status=&unassigned=` | 지정한 주에 배정된 작업 목록. `week_start`는 조회할 주의 월요일 날짜(`YYYY-MM-DD`)를 쿼리로 전달하며, 생략하면 사용자 시간대 기준 이번 주 월요일을 사용한다. `status`를 지정하면 해당 상태의 작업만 반환한다. `unassigned=true`이면 주 미배정 작업(`week_start = null`)만 반환하며 `week_start`와 함께 보내면 `422`다. | F, B2 | 확정 |
| POST | `/tasks/{id}/progress` | 실행 기록: `done` · `partial` · `postponed` · `skipped` | B2, F | 확정 |
| GET | `/tasks/{id}/progress` | 해당 작업의 실행·정정 이력을 발생 순서대로 반환한다. 이력이 없으면 `[]`다. | F, B2 | 초안 |
| POST | `/tasks/{id}/progress/{event_id}/corrections` | 같은 작업의 실행 기록을 정정한다. 원래 이벤트를 보존하고 정정 이벤트를 추가한다. | F, B2 | 초안 |
| POST | `/tasks/{id}/progress/{event_id}/undo` | [실행 취소]. 지정한 기록이 대체했던 값을 다시 적용하고 취소 이벤트를 남긴다. | F, B2 | 초안 |

### 일정 · 가용 시간

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| GET | `/load?week_start=` | 지정한 주의 남은 작업량과 사용 가능 시간을 계산한다. 해당 주의 가용 시간 행이 없으면 지난주 확정값 또는 기본 패턴 합계로 제안값(`confirmed=false`)을 만든 뒤 계산한다. `week_start`는 조회할 주의 월요일 날짜(`YYYY-MM-DD`)를 쿼리로 전달하며, 생략하면 사용자 시간대 기준 이번 주 월요일을 사용한다. | F, B2 | 확정 |
| PUT | `/availability` | 지정한 주의 가용 시간을 확정 값으로 저장한다. 요청 본문 예시 `{"week_start":"2026-11-23","available_minutes":480,"source":"user"}`. `week_start`는 가용 시간이 적용되는 주의 월요일 날짜(`YYYY-MM-DD`)이며, 생략하면 사용자 시간대 기준 이번 주 월요일로 저장한다. `source`는 `user`(직접 입력)·`chat`(대화) 중 하나다. | F, B2 | 확정 |
| GET/PUT | `/availability-pattern` | 온보딩에서 받은 기본 패턴 `{weekday_minutes, weekend_minutes}` 조회·저장 | F | 확정 |
| POST | `/availability/{week_start}/confirm` | [좋아]. 제안값(`confirmed=false`)을 그대로 확정한다. | F | 확정 |
| POST | `/availability/{week_start}/undo` | [실행 취소]. 해당 주의 직전 값·출처·확인 상태를 복원한다. 이후 변경이 있으면 `409`. | F, B2 | 확정 |
| GET | `/constraints` | 내 고정 일정(수업·알바·팀플) 목록. 없으면 `[]` | F, B2 | 초안 |
| POST | `/constraints` | 고정 일정 추가 `{title, day_of_week, start_time, end_time, valid_from?, valid_until?}` → `201` | F, B2 | 초안 |
| PATCH | `/constraints/{id}` | 보낸 필드만 수정 → `200` | F, B2 | 초안 |
| DELETE | `/constraints/{id}` | 고정 일정 삭제 → `204`. 없거나 다른 사용자 소유면 `404` | F, B2 | 초안 |
| GET | `/calendar?view=week&start=` | 주/월 단위 시간 배치 (CalendarView용) | F | 초안 |

### 재계획

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| POST | `/proposals` | 조정안 생성 (`pending`, 영향 `impact` 계산 포함) | B2 | 확정 |
| GET | `/proposals/{id}` | 조정안 조회 (ReplanCard 렌더링용) | F | 확정 |
| POST | `/proposals/{id}/approve` | 승인 → 작업 실제 반영 + 변경 이력. `base_plan_version`이 현재 계획 버전과 다르면 `409` | F | 확정 |
| POST | `/proposals/{id}/reject` | 거절 | F | 확정 |
| GET | `/proposals/{id}/logs` | 변경 이력 조회 | F | 확정 |
| GET | `/proposals?status=&limit=` | 전체 변경 이력. 내 조정안 최신순 + 각 이력·관련 작업 제목. 아래 [전체 변경 이력](#get-proposals-전체-변경-이력) 참고 | F | 구현 |
| POST | `/proposals/{id}/revert` | [재계획 되돌리기]. 승인 이후 계획이 바뀌지 않았을 때만 변경 전 작업 값을 복원한다. 아래 [재계획 되돌리기](#post-proposalsidrevert-초안) 참고 | F | 초안 |

### 채팅 · 대화

| 메서드 | 경로 | 설명 | 주 사용자 | 상태 |
| --- | --- | --- | --- | --- |
| POST | `/chat` | 사용자 메시지 처리, 실제 주간 작업 조회, 최근 대화 맥락 활용 및 메시지 저장. 온보딩 변경안에서는 `action` 및 초안 카드도 처리한다. 현재 JSON 응답 지원. | F → B2 | 초안 (기본 연동 구현) |
| POST | `/chat/start` | 채팅 진입 시 학기·목표 상태를 확인하고 필요한 첫 AI 메시지 또는 후속 질문을 저장·반환한다. | F → B2 | 초안 (신규) |
| GET | `/conversations/{id}/drafts/{draft_id}` | 학기·목표 초안의 최신 상태와 확정 결과 조회. | F | 초안 (신규) |
| GET | `/conversations` | 대화 목록 | F | 초안 |
| GET | `/conversations/{id}/messages` | 대화 기록 | F | 초안 |
| DELETE | `/conversations/{id}` | 대화와 소속 메시지를 삭제한다. 아래 [대화 삭제](#delete-conversationsid-초안) 참고 | F | 초안 |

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
| GET | `/reviews/semester?semester_id=` | 학기 리포트 근거 수치 (학기 합계·주별 추이·목표·마일스톤 달성 수). 아래 [학기 리포트 수치 API](#학기-리포트-수치-api) 참고 | F·B2 | 구현 |
| GET | `/rewards` | 도토리 잔액과 지급 이력. 아래 [보상 API 상세 계약](#보상-api-상세-계약초안) 참고 | F | 초안 |
| POST | `/rewards/feed` | 다람쥐에게 도토리 1개 주기. 잔액이 없으면 `409`. 아래 [보상 API 상세 계약](#보상-api-상세-계약초안) 참고 | F | 구현 |

### 기억 API 상세 계약(초안)

`GET /memories`는 사용자가 설정에서 관리할 수 있도록 꺼 둔 기억도 반환한다. 예시 응답은 다음과 같다.

```json
[{"id":8,"kind":"stated","content":"코딩은 30분 단위로 나눠서 추천해 줘","scope":"코딩 작업","source":"user_message","evidence":[{"message_id":21}],"sample_size":1,"status":"active","last_confirmed_at":null}]
```

| 동작 | 요청 예시 | 성공 결과 |
| --- | --- | --- |
| 내용·적용 범위 수정 | `PATCH /memories/8`에 `{"content":"코딩은 45분 단위로 나눠 줘","scope":"코딩 작업"}` | `200`, 수정한 기억 객체 |
| 추천에서 끄기 | `PATCH /memories/8`에 `{"status":"off"}` | `200`, `status`가 `off`인 기억 객체 |
| 추천에서 다시 켜기 | `PATCH /memories/8`에 `{"status":"active"}` | `200`, 수정한 기억 객체. 추론 기억은 확인 조건도 충족해야 추천에 사용 |
| 추론한 패턴 확인 | `POST /memories/{id}/confirm`에 `{}` | `200`, `last_confirmed_at`이 기록된 기억 객체 |
| 삭제 | `DELETE /memories/8` | `204`, 본문 없음 |

- `kind`는 기억의 출처(`stated` 또는 `inferred`), `status`는 추천 사용 설정(`active` 또는 `off`)이다. 추론 기억은 `active`이고 `last_confirmed_at`이 있을 때만 장기 추천에 사용한다.
- 끄면 설정 목록에 남고 추천에서 제외한다. 삭제하면 추천용 기억과 연결된 근거 참조를 제거한다. 원본 대화 삭제는 별도 동작이다.
- 기억 생성 HTTP 경로는 없다. B2가 대화에서 저장할 때 `memory_service.create_memory(db, user_id, MemoryCreate)`를 호출한다. 추천에 쓸 기억은 `memory_service.list_usable_memories`(켜져 있고, 추론 기억은 확인된 것만)로 조회한다.
- `PATCH`는 `content`·`scope`·`status`만 받는다. `content`·`status`는 `null`로 비울 수 없고 `scope`는 `null`로 비울 수 있다. `kind` 등 다른 필드는 `422`다.
- 없거나 다른 사용자의 기억이면 `404` `{"detail":"기억을 찾을 수 없습니다."}`.

#### B2-07 Learner 채팅 및 추천 연동

- `ENABLE_MEMORY_CHAT=true` 또는 `ENABLE_INTEGRATED_CHAT=true`일 때 `/chat`의 명시적 기억 경로를 사용한다. 예: `코딩은 30분씩 나눠서 추천해줘`(지속적 추천 요청), `난 저녁에 코딩이 더 잘돼`(저장 의사 확인), `기억해: 코딩은 저녁에 집중이 잘돼`(명시적 저장), `기억 목록`, `기억 #8 수정: 코딩은 45분씩 나눠서 추천해줘`, `기억 #8 꺼줘`, `기억 #8 켜줘`, `기억 #8 확인`, `기억 #8 삭제`. `이건 기억하지 마`는 직전 발화로 실제 생성된 동일 기억을 특정할 수 있을 때만 삭제하고, 그 외에는 대상 확인을 안내한다. 원본 대화는 남는다.
- 기억 저장은 기존 B1 기억 서비스의 잠금 내부 함수를 통해 `kind=stated`, `source=user_message`, 원본 메시지 ID, `sample_size=1`, 적용 범위를 기록한다. 메시지와 기억 변경은 동일 트랜잭션이다. 같은 종류·범위의 기존 기억은 자동 덮어쓰거나 다시 켜지 않는다. 민감한 자유 텍스트·일시적 상태·복합 업무 지시를 자동 기억으로 저장하지 않는다. LLM은 이 경로에서 호출하지 않는다.
- Planner/Adjuster는 기존 API에 저장된 기억도 매번 다시 조회한다. `active`인 진술 및 확인된 추론 중 지원하는 형식(작업 단위 5~180분, 집중 시간대, 특정 작업 유지 선호)만 구조화한다. 지원하지 않는 기억은 설정 목록에 남을 수 있지만 추천 프롬프트에는 보내지 않는다. 같은 종류·범위의 진술 기억을 추론보다 우선하고 같은 출처는 최신 행을 우선한다. 집중 시간대는 일별 배정을 확정하지 않는다. Mock Planner는 해당 작업 단위를 반영하고 Mock Adjuster는 같은 마감 조건에서 선호 작업을 유지하도록 후보 순서를 조정한다. 실제 마감 및 시간 검증은 항상 우선한다.
- 추천에 쓰이는 선호가 변경되면 기존 `plan_version`을 증가시켜 이전 목표 초안/조정안의 승인을 차단한다. 기존 보수적인 버전 정책에 따라 이미 승인한 조정안의 되돌리기도 409가 될 수 있다. 추론 기억 내용을 수정하거나 범위를 변경하면 이전 확인은 무효화한다. 일반 채팅 LLM의 최근 기록에서 기억 전용 턴을 제외하며 과거 대화 재처리로 기억을 복구하지 않는다. 기존 대화·과거 초안에 남아 있는 문구나 확정 계획을 자동으로 삭제하는 것은 아니다.
- 채팅은 기존 `memory_panel` (`ref={}`)을 반환한다. 프론트는 현재 `/memories` 데이터로 기존 기억 관리 화면을 재사용한다. 기존 API 및 DB 스키마는 변경하지 않는다.
- P1 초기 읽기 전용 분석: `내가 어떤 패턴이 있어?`는 최근 28일의 본인 활성 목표·미보관 작업별 최신 기록(취소 이벤트 제외)을 확인한다. 서로 다른 작업 기록 3개 이상 및 명시적 시간 초과 피드백 2개 이상일 때만 표본 수와 근거 이벤트 ID로 가능성을 안내한다. 이 임시 기준은 팀 합의 전이며 장기 기억을 자동 생성하거나 시간을 자동 보정하지 않는다. 수행 당시 예상 시간 스냅샷·충분한 표본과 확인 정책은 후속 P1 범위다.

### 대화 조회 API 상세 계약(초안)

- `GET /conversations`는 내 대화를 최근 메시지 순으로 반환한다. 대화가 없으면 `[]`다.

```json
[{"id":7,"title":"이번 주에는 4시간만 쓸 수 있어. 계획을 조정해 줘.","created_at":"2026-11-23T05:30:00Z","updated_at":"2026-11-23T05:31:10Z"}]
```

- `title`은 첫 사용자 메시지의 앞 40자다. 아직 사용자 메시지가 없으면 `null`이다. `updated_at`은 마지막 메시지 시각이다.
- `GET /conversations/{id}/messages`는 메시지를 저장 순서대로 반환한다. `ui_blocks`는 `/chat` 응답에서 보낸 것과 같다.

```json
[
  {"id":30,"conversation_id":7,"role":"user","content":"이번 주에는 4시간만 쓸 수 있어. 계획을 조정해 줘.","ui_blocks":[],"created_at":"2026-11-23T05:30:00Z"},
  {"id":31,"conversation_id":7,"role":"assistant","content":"이대로 조정할까요?","ui_blocks":[{"type":"replan_card","ref":{"proposal_id":12}}],"created_at":"2026-11-23T05:31:10Z"}
]
```

- 없거나 다른 사용자의 대화면 `404` `{"detail":"대화를 찾을 수 없습니다."}`.
- 일반 대화·메시지 생성 HTTP 경로는 없다. B2의 `/chat` 및 신규 `/chat/start`가 B1의 `conversation_service` 등을 통해 저장한다.
  - `save_chat_turn(db, user_id, conversation_id, user_content=..., assistant_content=...)`: `/chat`에서 사용한다. 새 대화 생성, 사용자 메시지 저장, AI 응답 저장을 하나의 트랜잭션으로 처리한다. 저장 실패 시 해당 메시지 저장 트랜잭션을 롤백한다. 변경안에서는 AI `ui_blocks`, 수집 상태 및 상태 버전을 함께 저장하도록 확장한다. 초안 확정과 업무 데이터의 저장은 별도의 B1 원자적 확정 서비스에서 처리하며, 메시지 저장이 실패해도 이미 확정된 초안을 중복 생성하지 않는다.
  - `start_conversation(db, user_id)`: 새 대화(`conversation_id: null`일 때)
  - `get_conversation(db, user_id, conversation_id)`: 요청한 대화가 사용자 소유인지 확인(아니면 `404`)
  - `add_message(db, user_id, conversation_id, MessageCreate(role, content, ui_blocks))`: `role`은 `user`·`assistant`, `ui_blocks`의 `type`은 아래 `ui.type` 표의 허용 타입만 사용한다(기존 7개, 변경안에서 `semester_card` 추가).
  - `list_messages(db, user_id, conversation_id, limit=N)`: 맥락용 최근 N개(오래된 순)
  - `set_pending_proposal(db, user_id, conversation_id, proposal_id | None)`: 확인 중인 조정안 지정·해제. 다른 사용자의 조정안이면 `404`

### DELETE /conversations/{id} (초안)

- 대화와 소속 메시지를 삭제하고 `204`를 반환한다. 없거나 다른 사용자 소유면 `404`다.
- 기억 정책(`docs/service-policy.md`)에 따라 원본 대화 삭제와 기억 삭제는 별도 동작이다. 대화를 지워도 저장된 기억은 남고, 그 대화의 메시지를 가리키던 근거 참조(`evidence`의 `{"message_id"}`)만 제거한다.
- 이 대화의 메시지 카드(`replan_card`)나 확인 중 참조(`pending_proposal_id`)가 가리키던 `pending` 조정안은 `rejected`로 바꾼다. 승인 카드가 대화 안에만 있어 삭제 후에는 사용자가 다시 볼 곳이 없기 때문이다. 거절과 같으므로 작업 배정은 그대로이고, 이미 기록한 가용 시간도 남는다.
- 변경안: 소속 AI 수집 상태와 학기·목표 초안은 삭제하거나 접근 불가 처리한다. 삭제한 대화의 초안은 확정할 수 없다. 재질문 전달 기록은 대화 참조를 `null`로 바꾸고 유지한다.
- 이미 반영한 학기·목표·작업·실행 기록과 승인한 조정안은 그대로 유지한다.
- 프론트는 삭제 전에 "대화 내용만 지워지고 계획과 기억은 남아요"를 안내하고, 확인하지 않은 조정안이 있으면 "아직 확인하지 않은 조정안은 거절돼요"를 함께 알린다.

### 주간 회고 API 상세 계약(초안)

- `GET /reviews/weekly?week=2026-11-23`의 `week`는 조회할 주의 월요일이다. 이미 생성한 회고를 반환하며, 해당 주의 회고가 아직 없으면 `404`다.
- `POST /reviews/weekly` 요청은 `{"week_start":"2026-11-23"}`다. 처음 생성하면 `201`, 같은 주에 다시 요청하면 기존 회고를 `200`으로 반환한다.
- B1이 기록을 집계해 `metrics`를 만들고 B2는 그 근거로 `narrative`를 작성한다. `references`에는 판단에 사용한 기록을 넣는다.
- 기록이 없는 주에 회고 생성을 요청하면 집계는 0, `references`는 `[]`이고, `narrative`는 `"이번 주에는 판단할 실행 기록이 부족해요."`다.
- `week_start`(POST)·`week`(GET)를 생략하면 이번 주 월요일이다. 월요일이 아니면 `422`다.
- **집계 기준:** 실행일(`performed_on`)이 그 주(월~일)인 실행 기록을 작업별로 모아, 가장 최근 기록(정정·실행 취소 반영)의 상태로 센다. 정정은 원래 실행일을 유지하므로 원래 주에 반영된다. 실행 취소로 `todo`가 된 작업은 세지 않는다.
- `metrics`는 `completed_task_count`·`partial_task_count`·`postponed_task_count`·`skipped_task_count`(작업 수)와 `completed_est_minutes`(완료한 작업의 예상 분 합계)다. `references`는 센 작업과 그 기준 기록 `[{"task_id","event_id"}]`이다.
- 회고는 생성 시점의 수치로 고정한다. 생성 후 추가된 기록은 같은 주 회고에 다시 반영하지 않는다.
- `narrative`는 생성 직후 `null`이다(기록 없는 주 제외). B2가 `review_service.set_narrative(db, user_id, review_id, NarrativeIn(narrative))`로 저장한다. 수치는 바꾸지 않는다.
- 처음 생성할 때 회고 도토리 3개를 지급한다(사용자·주차별 1회).
- 없는 회고 조회는 `404` `{"detail":"회고를 찾을 수 없습니다."}`.

성공 응답 예시

```json
{
  "id":6,
  "period":{"week_start":"2026-11-23","week_end":"2026-11-29"},
  "metrics":{"completed_task_count":1,"partial_task_count":1,"postponed_task_count":0,"skipped_task_count":0,"completed_est_minutes":60},
  "narrative":"주제 후보 정리를 마쳤고, 유사 서비스 조사는 절반까지 진행했어요.",
  "references":[{"task_id":1,"event_id":3},{"task_id":2,"event_id":5}]
}
```

#### B2-08 Reflector 연동 (옵트인)

- `ENABLE_REVIEW_CHAT=true` 또는 `ENABLE_INTEGRATED_CHAT=true`이면 채팅의 명시적 주간 회고 요청과 기존 `POST /reviews/weekly`를 동일 Reflector 생성 경로에 연결한다. 기본 false이면 위 기존 B1 계약을 유지한다. `이번 주 나 어땠어?`, `이번 주 회고하기`, `지난주 회고하기`, `2026-12-14 주 회고하기`를 지원한다. 날짜는 KST 월요일이며 미래 주는 새 회고를 생성하지 않는다. 연도 없는 날짜는 확인을 요청한다. 이번 주는 오늘까지의 실행일만 집계한다.
- B1의 기존 `compute_metrics` 및 `references` 계약은 유지한다. 대표 실행 근거는 작업별 최신 기록 최대 100개, 목표·마일스톤은 해당 기간의 현재 달성 확인 기록, 변경 이력은 실제 적용·되돌리기 로그(최대 30개)다. 취소 이벤트는 새 성취·사유로 해석하지 않는다. 상태가 todo인 미수행 관찰의 사유/피드백은 서술 근거에 포함할 수 있지만 완료 수치나 집계용 `references`는 바꾸지 않는다. 제목·완료 기준은 조회 시점의 메타데이터이며, 결과물을 외부 검증하지 않는다. 입력된 실제 소요 시간만 사건별 표시하며 예상 시간과 혼동하지 않는다.
- Real 모드는 기존 Gateway 어댑터로 `result_event_ids`, `blocker_event_ids`, `next_task_id`만 추천받는다. 서버가 후보 ID·중복·상태·JSON 스키마를 검증하고 B1 수치와 저장된 근거로 서술을 조합한다. 잘못된 출력/LLM 오류는 결정론적 근거 기반 문장으로 대체한다. 기록·달성·변경 근거가 없으면 모델을 호출하지 않는다. 자유 생성 문장을 그대로 저장하지 않는 안전 우선 P0 설계다. Mock은 실제 LLM을 호출하지 않는다.
- `narrative`에 한 줄 요약, 실제 결과, 사유와 맥락, 패턴·불확실성, 다음 행동을 저장한다. 활성 상태이며 지원 형식인 직접 진술 및 확인된 추론만 추천에 사용한다. 확인된 추론은 이번 주 관찰 사실과 구분한다. 주간 시간 부담 피드백은 가설로 표시하며 장기 습관을 단정하지 않는다. 다음 행동은 생성 시점의 미배정/다음 주 열린 작업 또는 가용 시간·결과물 확인 제안이며, 자동 배정·목표 변경·기억 생성은 없다.
- 생성된 회고와 수치·참조는 고정한다. 기존 회고의 `narrative`가 null이면 저장된 참조만 사용해 서술을 보완한다(현재 제목/완료 기준임을 표시). 이미 서술이 있으면 재생성하지 않는다. 기존 빈 기록 안내도 그대로 유지한다. 최초 생성과 도토리 지급은 기존 B1 잠금 내부 함수로 처리하고, 채팅에서 생성하는 경우 대화 저장까지 하나의 트랜잭션이다. LLM 호출 전후 스냅샷·계획 버전·대화 상태를 비교하고 달라지면 409로 재시도를 안내한다. 모델 호출 중 DB 트랜잭션/사용자 잠금을 유지하지 않는다.
- `review_panel`은 기존 `ref={"week_start":"YYYY-MM-DD"}` 계약으로 해당 주 회고를 표시한다. `회고 결과 더 알려줘`, `회고에서 막혔던 점 알려줘`, `회고 근거 알려줘`, `회고 기준 다음 주 뭐부터 할까`는 직전 회고 카드 또는 명시적 ISO 주차로 이미 저장된 회고를 읽는다. 후속 대화는 저장 시점 기준이며 계획을 변경하지 않는다. 과거 회고를 일반 LLM의 현재 기억으로 재주입하지 않는다. 기억을 삭제해도 이미 저장한 회고·원본 대화는 역사적 기록으로 유지된다.
- 회고 페이지에서 동일 회고를 조회한다. 그래프는 기존 검증된 수치와 현재 목표 단계 표시를 재사용하며 실제 시간 오차율·새 고급 그래프는 P1로 남긴다. 학기 전체 자유 생성 AI 서술, 자유로운 회고 후속 질의, 전체 습관 추론은 이번 범위가 아니다. 학기 이름 또는 `학기 #ID 회고하기`는 본인 학기의 기존 집계 서비스를 호출해 채팅에서 요약한다. 학기 회고 별도 저장 및 추가 보상은 없다.

### 학기 리포트 수치 API

학기 말 리포트(`docs/service-policy.md` 회고·리포트 신뢰성)의 근거 수치다. 수치는 코드가 계산하고, 서술은 B2가 이 수치만 근거로 쓴다.

- `GET /reviews/semester`는 오늘이 속한 학기, `GET /reviews/semester?semester_id=2`는 지정한 학기다. 없거나 다른 사용자 학기면 `404` `{"detail":"학기를 찾을 수 없습니다."}`.
- 저장하지 않고 조회할 때마다 계산한다. 그래서 학기 중에는 기록이 쌓이면 값이 바뀌고, 도토리도 지급하지 않는다. 서술(`narrative`) 저장은 아직 없다.
- **집계 범위:** 학기 시작일부터 `counted_until`(= min(오늘, 학기 종료일))까지 실행일이 있는 기록 중, **그 학기 목표의 작업** 기록만 센다. 학기 시작 전이면 `counted_until`은 `null`이고 수치는 0, `weekly`는 `[]`이다.
- `metrics`: 주간 회고와 같은 필드다. 학기 전체에서 작업별 가장 최근 기록의 상태로 센다. 예를 들어 1주차에 `partial`, 3주차에 `done`이면 학기 합계에는 완료 1건으로 들어간다.
- `weekly`: 학기 시작일이 속한 주의 월요일부터 `counted_until`이 속한 주까지, 주마다 주간 회고와 같은 규칙으로 센 값이다. 기록이 없는 주도 0으로 들어 있어 그래프에 그대로 쓸 수 있다. 첫 주는 학기 시작일 이후 기록만 센다.
- `goals`·`milestones`: 그 학기 목표와 소속 마일스톤 중 보관하지 않은 항목 수(`total`)와 달성 확인한 수(`completed`)다. 보관한 목표의 실행 기록은 `metrics`에 남는다(보관은 기록을 지우지 않는다).
- `references`: 학기 합계에 쓴 작업과 그 기준 기록 `[{"task_id","event_id"}]`이다.

성공 응답 예시 (`weekly`는 앞부분만)

```json
{
  "semester":{"id":2,"name":"2026-2","start_date":"2026-09-02","end_date":"2026-12-20"},
  "counted_until":"2026-11-25",
  "metrics":{"completed_task_count":12,"partial_task_count":3,"postponed_task_count":4,"skipped_task_count":1,"completed_est_minutes":1260},
  "goals":{"total":2,"completed":1},
  "milestones":{"total":6,"completed":3},
  "weekly":[
    {"week_start":"2026-08-31","metrics":{"completed_task_count":1,"partial_task_count":0,"postponed_task_count":1,"skipped_task_count":0,"completed_est_minutes":90}},
    {"week_start":"2026-09-07","metrics":{"completed_task_count":0,"partial_task_count":0,"postponed_task_count":0,"skipped_task_count":0,"completed_est_minutes":0}}
  ],
  "references":[{"task_id":1,"event_id":3},{"task_id":2,"event_id":9}]
}
```

### 보상 API 상세 계약(초안)

도토리는 코드가 지급한다(`docs/AIMO-S03-policy.md` 11번). B2·프론트는 지급을 요청하지 않고 결과만 조회한다.

`GET /rewards` 응답 예시(`200`)

```json
{
  "acorns":14,
  "task_minutes":120,
  "carry_minutes":0,
  "history":[
    {"id":2,"reward_type":"milestone","target_id":1,"minutes_delta":0,"acorn_delta":10,"created_at":"2026-11-23T05:31:00Z"},
    {"id":1,"reward_type":"task","target_id":2,"minutes_delta":120,"acorn_delta":4,"created_at":"2026-11-23T05:30:00Z"}
  ]
}
```

- `acorns`는 현재 잔액, `task_minutes`는 보상 자격이 있는 완료 작업의 고정 예상 분 합계, `carry_minutes`는 다음 도토리까지 쌓인 분(`task_minutes % 30`)이다.
- `history`는 최근 거래부터 온다. `reward_type`은 `task`·`milestone`·`goal`·`weekly_review`·`feed`, `acorn_delta`는 지급이면 양수, 회수·먹이주기면 음수다.
- 지급 시점
  - 작업: 실행 기록·정정·실행 취소로 작업이 `done`이 되거나 `done`에서 벗어날 때. 작업의 보상 분은 작업이 처음 계획에 들어갈 때의 예상 분으로 고정한다(조정안의 `set_minutes`로 바뀌지 않는다). 부분 완료는 보상하지 않는다.
  - 마일스톤 10개·목표 30개: 달성 확인(`POST /milestones/{id}/complete`, `POST /goals/{id}/complete`) 때 대상별 1회.
  - 주간 회고 3개: 그 주 회고를 처음 생성할 때(`POST /reviews/weekly`) 사용자·주차별 1회.
- 지급·회수는 상태 변경과 같은 트랜잭션에서 처리한다. 같은 완료 보고를 다시 보내거나 달성 확인을 다시 요청해도 추가 지급하지 않는다.
- 먹이주기 `POST /rewards/feed`
  - 본문 없음. 잔액을 1 줄이고 `200` `{"acorns":13}`(남은 잔액)을 준다.
  - 잔액이 1보다 작으면 바꾸지 않고 `409` `{"detail":"줄 수 있는 도토리가 없어요."}`.
  - 먹이도 원장에 거래로 남는다. `history`에 `reward_type: "feed"`, `target_id: 0`, `acorn_delta: -1`, `minutes_delta: 0`, `cause_event_id: null`로 보인다. 그래서 `acorns`는 항상 `history`의 `acorn_delta` 합계와 같다.
  - **잔액은 음수가 될 수 있다(2026-12-17 결정).** 먹이를 준 뒤 작업 완료를 취소하면 회수가 그대로 적용된다. 0에서 멈추면 완료 → 먹이 → 취소 → 재완료를 반복해 도토리를 계속 얻을 수 있기 때문이다. 다시 완료하면 0으로 돌아온다. 프론트는 음수 잔액을 0개로 표시해도 된다. 음수이면 먹이주기는 `409`다.
  - 버튼 연타로 두 번 요청하면 두 개가 차감된다. 프론트는 요청 중 버튼을 잠근다.
  - 프론트 버튼 전용이다. AI(B2)는 호출하지 않는다.

## 요청·응답 예시

엔드포인트의 합의 상태는 위 표를 따른다. 아래 예시의 `semester_id`, 작업의 `week_start`, 마일스톤의 `completion_criteria`, 생성 성공 응답은 데이터 모델과 맞춘 계약 초안이다.

### POST /semesters · GET /semesters/current

`POST /semesters` 요청 예시:

```json
{"name":"2026-2","start_date":"2026-09-01","end_date":"2026-12-20"}
```

- 성공하면 `201`과 `{"id":2,"name":"2026-2","start_date":"2026-09-01","end_date":"2026-12-20"}`를 반환한다. `GET /semesters/current`도 같은 객체를 `200`으로 반환한다.
- `GET /semesters`는 같은 객체의 배열을 시작일 최신순으로 반환한다. 끝난 학기도 포함한다. 학기가 끝난 뒤 `GET /reviews/semester`를 `semester_id` 없이 부르면 오늘이 속한 학기(없으면 `404`)를 보므로, 지난 학기 리포트는 이 목록의 `id`로 조회한다.
- 종료일은 시작일과 같거나 늦어야 한다. 어기면 `422`다.
- 같은 사용자의 기존 학기와 하루라도 겹치면 저장하지 않고 `409`와 `{"detail":"기존 학기와 기간이 겹칩니다."}`를 반환한다. 바로 이어지는 학기(예: 12/20 종료 → 12/21 시작)는 허용한다.
- **현재 학기:** 종료일이 오늘(한국 날짜)과 같거나 이후인 학기 중 시작일이 가장 빠른 학기다. 학기 중에는 진행 중인 학기, 방학이나 학기 시작 전에는 다가오는 학기가 된다. 종료일 당일까지는 그 학기다. 해당 학기가 없으면 `404`와 `{"detail":"설정된 학기가 없습니다."}`를 반환한다.
- `POST /goals`는 같은 기준으로 현재 학기를 찾아 연결한다.
- 학기 수정은 아래 `PATCH /semesters/{id}`를 따른다.
- 변경안: 학기가 없더라도 채팅 진입은 가능하다. 채팅에서 학기를 수집하고 `semester_card`로 확인한 뒤 B2가 B1 서비스를 호출한다. 기존 학기의 기간이 동일하면 새로 만들지 않고 재사용한다. 미래 학기의 계획 기준일은 `max(오늘, 학기 시작일)`이며 학기 기간과 겹치는 주에만 초기 작업을 배정한다(Planner 연동 필요).

### PATCH /semesters/{id} (초안)

- `{name?, start_date?, end_date?}` 중 보낸 필드만 수정하고 `200`과 학기 객체를 반환한다. 세 필드 모두 `null`로 비울 수 없고 다른 필드를 보내면 `422`다.
- 수정 후 종료일이 시작일보다 빠르면 `422`다.
- 수정 후 기간이 다른 학기와 하루라도 겹치면 `POST /semesters`와 같이 `409` `{"detail":"기존 학기와 기간이 겹칩니다."}`다. 수정 중인 학기 자신은 비교에서 제외하고, 바로 이어지는 학기는 허용한다.
- 학기 기간을 줄여 기존 작업이 범위를 벗어나면 저장하지 않고 `409`와 영향받는 항목을 반환한다(`docs/AIMO-S03-policy.md` 3번 — 영향을 먼저 보여주고 조정 제안). 오류 형식의 예외로 `affected`가 추가된다.

```json
{"detail":"학기 범위를 벗어나는 계획이 있어요. 먼저 조정해 주세요.","affected":{"milestone_ids":[3],"task_ids":[7,8]}}
```

- 범위를 벗어난 기준: 이 학기 목표의 할 일(`todo`·`partial`, 보관 제외) 중 배정된 주(월~일)가 새 기간과 하루도 겹치지 않는 작업이다. 주 미배정(`week_start: null`)·완료·건너뛴 작업은 해당하지 않는다. `milestone_ids`는 벗어난 작업이 속한 마일스톤이다.
- 학기가 수요일에 시작해도 그 주 월요일이 `week_start`인 작업은 벗어난 것으로 보지 않는다. `month_index`는 날짜가 아니라 목표 안의 상대 순서이므로 마일스톤 자체는 기간을 판정하지 않는다.
- 목표 `deadline`이 학기 종료일 이후여도 막지 않는다. 학기 종료일을 마감으로 자동 적용하지 않는 원칙(`docs/data-model.md` Goal)과 맞춘다.
- 없거나 다른 사용자 학기면 `404` `{"detail":"학기를 찾을 수 없습니다."}`.

### POST /goals

사용자가 목표 초안을 확정하면 B2가 B1에 다음 요청을 보낸다. 이 절은 기존 단일 목표 API 계약이다. 신규 채팅의 여러 목표 확정은 같은 `GoalCreate` 형식을 배열로 사용하되, B1 내부 일괄 확정 서비스에서 한 트랜잭션으로 처리한다. `POST /goals`를 목표별로 반복 호출하지 않는다.

```json
{
  "title": "포트폴리오 프로젝트 완성",
  "description": "학기 안에 시연 가능한 프로젝트를 완성한다.",
  "completion_criteria": "작동하는 데모와 프로젝트 소개 자료 완성",
  "deadline": null,
  "milestones": [
    {"title": "프로젝트 기획 확정", "month_index": 1, "completion_criteria": "주제와 핵심 기능 목록 확정"},
    {"title": "데모 완성", "month_index": 2, "completion_criteria": "핵심 기능을 직접 시연할 수 있음"}
  ],
  "tasks": [
    {"title": "주제 후보 3개 정리", "est_minutes": 60, "milestone_index": 0, "done_criteria": "후보 3개와 장단점 메모 작성", "week_start": "2026-11-23"}
  ]
}
```

- B1은 인증 사용자의 현재 학기를 찾아 `semester_id`를 연결한다. 현재 학기가 없거나 하나로 정할 수 없으면 저장하지 않고 `409`와 `{"detail":"목표를 저장할 학기를 먼저 설정하거나 선택해 주세요."}`를 반환한다.
- `month_index`는 목표 안에서 첫 달을 `1`로 센다. `milestone_index`는 이 요청의 `milestones` 배열에서 첫 항목을 `0`으로 센다. 범위를 벗어나면 `422`다.
- `milestone_index`를 생략하거나 `null`로 보내면 마일스톤 미연결 작업이다. `week_start`를 생략하거나 `null`로 보내면 주 미배정 작업이다. 두 값은 독립적이다.
- 목표·마일스톤·작업은 함께 저장한다. 하나라도 검증에 실패하면 어느 항목도 생성하지 않는다.
- 성공 응답 예시(`201`)

```json
{"id":1,"semester_id":2,"title":"포트폴리오 프로젝트 완성","description":"학기 안에 시연 가능한 프로젝트를 완성한다.","completion_criteria":"작동하는 데모와 프로젝트 소개 자료 완성","deadline":null,"status":"active","completed_at":null,"archived_at":null}
```

### GET /goals/{id}/roadmap

목표를 생성한 뒤 프론트는 응답의 `id`로 로드맵을 조회한다. 다음은 `GET /goals/1/roadmap`의 `200` 응답 예시다.

```json
{
  "goal": {"id":1,"semester_id":2,"title":"포트폴리오 프로젝트 완성","description":"학기 안에 시연 가능한 프로젝트를 완성한다.","completion_criteria":"작동하는 데모와 프로젝트 소개 자료 완성","deadline":null,"status":"active","completed_at":null,"archived_at":null},
  "milestones": [
    {
      "id":10,"goal_id":1,"title":"프로젝트 기획 확정","month_index":1,"completion_criteria":"주제와 핵심 기능 목록 확정","status":"todo","completed_at":null,"archived_at":null,
      "tasks":[{"id":1,"goal_id":1,"milestone_id":10,"title":"주제 후보 3개 정리","est_minutes":60,"done_criteria":"후보 3개와 장단점 메모 작성","week_start":"2026-11-23","status":"todo","progress_percent":0,"archived_at":null}]
    },
    {
      "id":11,"goal_id":1,"title":"데모 완성","month_index":2,"completion_criteria":"핵심 기능을 직접 시연할 수 있음","status":"todo","completed_at":null,"archived_at":null,"tasks":[]
    }
  ],
  "unassigned_tasks":[]
}
```

- `unassigned_tasks`에는 `milestone_id`가 `null`인 작업이 들어간다. 마일스톤에 연결되어 있고 주만 미배정인 작업은 해당 마일스톤의 `tasks`에 들어간다.
- 같은 목표에 작업을 나중에 추가할 때는 `POST /goals/1/tasks`에 저장된 `milestone_id`를 보낸다. 예: `{"title":"기능 후보 정리","est_minutes":45,"done_criteria":"핵심 기능 3개 작성","milestone_id":10,"week_start":"2026-11-30"}`.

### 작업 조회·추가·수정

- 작업 응답 객체는 로드맵의 작업과 같다: `{"id","goal_id","milestone_id","title","est_minutes","done_criteria","week_start","status","progress_percent","archived_at"}`.
- `GET /tasks`는 `id` 순서의 배열을 반환한다. 다른 사용자의 작업은 포함하지 않는다. `status`가 상태 값 5개 외의 값이면 `422`다.
- `GET /tasks/{id}`: 없거나 다른 사용자의 작업이면 `404` `{"detail":"작업을 찾을 수 없습니다."}`.
- `POST /goals/{id}/tasks`: 성공하면 `201`과 작업 객체. 목표가 없거나 다른 사용자 소유면 `404`다. `milestone_id`가 같은 목표의 마일스톤이 아니면 `422` `{"detail":"milestone_id가 이 목표의 마일스톤이 아닙니다."}`. `done_criteria`는 필수다.
- `PATCH /tasks/{id}`: `title`·`done_criteria`만 받고 보낸 필드만 수정해 `200`과 작업 객체를 반환한다. 두 필드는 `null`로 비울 수 없다. 예상 시간·주 배정·상태 등 다른 필드를 보내면 `422`다(예상 시간·주 배정은 조정안, 상태·진행률은 실행 기록 절차를 따른다).
- 계획 버전: 주에 배정된 작업이 생기면(`POST /goals`, `POST /goals/{id}/tasks`에서 `week_start`가 있는 작업) 서버가 계획 버전을 1 올린다. 제목·완료 기준 수정과 주 미배정 작업 추가는 부하에 영향이 없어 올리지 않는다.

### 작업 실행 기록 등록·조회·정정

- 자연어 채팅에서 새 실행 이벤트를 저장한 경우 기존 `task_card.ref`에 선택적 `progress_event_id`를 반환한다. 프론트는 해당 ID로 기존 실행 취소 API를 호출한다. 조회 카드·확인 질문·중복 응답에는 새 이벤트 ID를 발급하지 않는다.
- 채팅에서 상태가 명시되지 않은 수행 메모(미수행 사유, 소요 시간, 정성적 피드백)는 B1 내부 서비스로 기존 상태·진행률·주 배정을 보존한 실행 이벤트를 남긴다. 외부 등록 API에 `todo` 등 신규 상태를 추가하지 않는다. 실제 시간이 없는 경우 `null`로 저장한다.

`POST /tasks/2/progress` 요청 예시

```json
{"status":"partial","percent":50,"note":"조사 자료의 절반을 정리함","reason":"","actual_minutes":null,"performed_on":"2026-11-23"}
```

- `percent`는 지금까지의 전체 진행률이다. `partial`은 1~99 정수 `percent`가 필수이며, 누락되거나 범위를 벗어나면 `422`다. AI와 수동 입력에 같은 검증을 적용한다. `done`은 생략 시 100이다. B2는 “조금 했어”처럼 비율이 모호하면 기록 전에 한 번 확인한다.
- `performed_on`은 사용자가 실제로 작업한 한국 날짜다. 생략하면 입력 당시 한국 날짜를 쓴다. “어제 했어”라면 B2가 어제 날짜를 보낸다. 서버는 접수 시각을 `recorded_at`(UTC)으로 따로 저장한다.
- `postponed`·`skipped`는 기존 진행률을 유지한다. `reason`에는 사용자가 말한 사유만 담는다. 실제 소요 시간을 모르면 `actual_minutes`는 `null`이다.
- 성공 응답 예시(`201`). `task`에는 갱신한 작업을 반환한다.

```json
{"task":{"id":2,"goal_id":1,"milestone_id":10,"title":"유사 서비스 조사","est_minutes":90,"done_criteria":"비교표 작성","week_start":"2026-11-23","status":"partial","progress_percent":50,"archived_at":null},"event_id":5}
```

`GET /tasks/2/progress` 응답 예시(`200`, 초안)

```json
[{"id":5,"task_id":2,"status":"partial","percent":50,"note":"조사 자료의 절반을 정리함","reason":"","actual_minutes":null,"performed_on":"2026-11-23","recorded_at":"2026-11-23T05:30:00Z","corrects_event_id":null}]
```

사용자가 “절반이 아니라 70%였어”라고 정정하면 `POST /tasks/2/progress/5/corrections`에 다음 요청을 보낸다.

```json
{"status":"partial","percent":70,"note":"사용자가 진행률을 70%로 정정"}
```

- B1은 원래 이벤트 `5`를 보존하고 `corrects_event_id: 5`인 이벤트를 추가한다. 정정 이벤트는 원래 `performed_on`을 유지하고 `recorded_at`만 새로 기록한다. 성공은 `201`과 등록 때와 같은 `{task, event_id}` 형식이다.
- [실행 취소]: 방금 만든 정정 이벤트가 `6`이라면 `POST /tasks/2/progress/6/undo`에 `{}`를 보내 50%를 복구한다. B1은 `corrects_event_id: 6`인 새 이벤트를 추가하고 `201`과 `{task, event_id}`를 반환한다.
- MVP 초안에서는 현재 상태를 만든 최신 유효 이벤트만 정정·취소할 수 있다. 이후 실적이 추가됐거나 이미 대체된 이벤트를 요청하면 `409`를 반환한다. 다른 작업에 속한 이벤트는 `404`다.
- 이벤트 추가, 작업 현재 상태 갱신, 계획 버전 증가, 해당 시 도토리 누적 분·거래 기록은 한 트랜잭션으로 처리한다.
- 등록·정정의 `status`는 `done`·`partial`·`postponed`·`skipped`만 받는다(`todo`로 되돌리기는 실행 취소로만). `done`의 `percent`는 생략하거나 `100`, `postponed`·`skipped`는 `percent`를 보내지 않는다. 정의되지 않은 필드를 보내면 `422`다.
- 정정은 원래 기록 직전 상태로 되돌린 뒤 정정 내용을 적용한다. 예를 들어 미룸(`postponed`, 주 배정 해제)을 완료로 정정하면 원래 주 배정이 돌아온다. 정정 요청에는 `performed_on`을 보내지 않는다(원래 날짜 유지).
- 실행 취소 이벤트의 `status`·`percent`는 복원된 작업 상태다. 첫 기록을 취소하면 `todo`·0%로 돌아간다.
- 작업이 없거나 다른 사용자 소유면 `404` `{"detail":"작업을 찾을 수 없습니다."}`, 이벤트가 그 작업의 것이 아니면 `404` `{"detail":"실행 기록을 찾을 수 없습니다."}`. 최신 이벤트가 아니면 `409`.
- 계획 버전은 작업 상태·진행률·주 배정이 실제로 바뀔 때만 올린다. 같은 보고를 다시 보내면 이벤트는 남지만 상태와 버전은 그대로다.

### GET /load 및 PUT /availability

주간 가용 시간 입력 예시 — `PUT /availability`

```json
{"week_start":"2026-11-23","available_minutes":480,"source":"user"}
```

성공 응답 예시(`200`, 초안)

```json
{"week_start":"2026-11-23","available_minutes":480,"source":"user","confirmed":true}
```

- 그 주 첫 접속 때 행이 없으면 서버가 지난주 확정값(`source=last_week`) 또는 기본 패턴 합계(`source=pattern`)로 `confirmed=false` 행을 만든다. 프론트는 “이번 주도 9시간으로 할까?”와 [좋아]·[바꿀래]를 표시한다.
- [좋아]는 `POST /availability/2026-11-23/confirm`, [바꿀래]는 `PUT /availability`(`source=user`)로 처리한다. 대화로 바뀐 값은 `source=chat`으로 즉시 저장한다. 기본 패턴은 바꾸지 않는다.
- 여유 비율은 서버 설정값 하나(MVP 20%)로 관리하며 요청·행에 저장하지 않는다.
- `PUT /availability`·`POST /availability/{week_start}/confirm`·`POST /availability/{week_start}/undo`는 모두 `200`과 위 응답 형식(`{week_start, available_minutes, source, confirmed}`)을 반환한다. `week_start`가 월요일이 아니거나 `source`가 `user`·`chat`이 아니면 `422`다.
- [좋아]: 이미 확정된 값이면 그대로 `200`. 그 주에 값도 없고 지난주 확정값·기본 패턴도 없으면 `409`.
- [실행 취소]: 그 주의 마지막 변경(입력·확인) 직전의 값·출처·확인 상태를 복원한다. 변경 이력이 없거나 마지막 이력이 이미 취소면 `409` `{"detail":"되돌릴 가용 시간 변경이 없습니다."}`. 첫 입력을 취소하면 그 주 값이 없어져 `available_minutes`·`source`·`confirmed`가 `null`이다(다음 조회 때 제안값을 다시 만든다).
- 계획 버전: 그 주 가용 분이 바뀔 때(입력·취소)만 올린다. 확인([좋아])과 제안값 자동 생성은 올리지 않는다.
- `GET /availability-pattern`은 `200` `{"weekday_minutes":60,"weekend_minutes":120}`, 아직 없으면 `404`. `PUT`은 같은 형식으로 저장하고 `200`을 반환한다. 이미 만들어진 주차 값은 바꾸지 않는다.

이번 주 부하 조회 예시 — `GET /load?week_start=2026-11-23`

```json
{"available_minutes":480,"availability_source":"user","availability_confirmed":true,"usable_minutes":384,"remaining_minutes":255,"overload_minutes":0,"over_available_minutes":0,"load_status":"within","feasible":true}
```

- 이 시연은 여유 시간 20%를 적용한다. 480분 중 계획에 쓸 수 있는 시간은 384분이다.
- 작업 1은 완료, 작업 2는 90분 중 50% 완료, 작업 3은 120분 미착수, 작업 4는 90분 미착수다. 이번 주 남은 작업량은 `45 + 120 + 90 = 255분`이다.
- `usable_minutes = floor(available_minutes × (1 − 여유 비율))`. `overload_minutes`는 배정 한도 대비 초과, `over_available_minutes`는 가용 시간 대비 초과다.
- `load_status`: `within`(배정 한도 이하) · `using_buffer`(배정 한도 초과, 가용 시간 이하) · `needs_adjustment`(가용 시간 초과). 프론트는 `using_buffer`에 경고만, `needs_adjustment`에 조정 필요를 표시한다.
- 제안값으로 계산했으면 `availability_confirmed: false`이고 프론트는 가용 시간 옆에 **확인 전**을 표시한다.
- 지난주 값도 기본 패턴도 없는 첫 사용 상태에서만 `available_minutes`, `usable_minutes`, `overload_minutes`, `over_available_minutes`, `load_status`, `feasible`이 `null`이다. `remaining_minutes`는 배정된 작업으로 계산한다.
- `available_minutes: 0`이면 가용 시간이 0분으로 확정된 상태다. 미입력과 구분한다.

### POST /proposals

사용자가 “이번 주에는 4시간만 쓸 수 있어. 계획을 조정해 줘”라고 하면 B2는 먼저 `PUT /availability`로 240분(`source=chat`)을 즉시 기록한다. 그 값으로 다시 계산한 부하를 근거로 작업 재배치만 담은 조정안을 요청한다.

```json
{
  "week_start":"2026-11-23",
  "reason":"이번 주 가용 시간이 4시간으로 줄어 배정 한도를 63분 초과함",
  "changes":[{"task_id":4,"action":"postpone"}]
}
```

응답 예시(`201`). `GET /proposals/12`도 같은 필드를 반환한다.

```json
{
  "id":12,
  "status":"pending",
  "week_start":"2026-11-23",
  "base_plan_version":7,
  "reason":"이번 주 가용 시간이 4시간으로 줄어 배정 한도를 63분 초과함",
  "changes":[{"task_id":4,"action":"postpone"}],
  "impact":{
    "current":{"available_minutes":240,"usable_minutes":192,"remaining_minutes":255,"overload_minutes":63,"over_available_minutes":15,"load_status":"needs_adjustment","feasible":false},
    "after_proposal":{"available_minutes":240,"usable_minutes":192,"remaining_minutes":165,"overload_minutes":0,"over_available_minutes":0,"load_status":"within","feasible":true}
  }
}
```

- 지원 액션은 `postpone`, `set_minutes`, `assign_week`다. `set_minutes`에는 `new_est_minutes`, `assign_week`에는 월요일 날짜 `week_start`가 필요하다(예: `{"task_id":4,"action":"assign_week","week_start":"2026-11-30"}`). `assign_week`로 미룬 작업을 재배정하면 진행률 0%는 `todo`, 1~99%는 `partial`로 돌아간다. 지원하지 않는 액션이나 필수값 누락은 `422`다.
- `postpone`은 작업을 `postponed`로 바꾸고 `week_start`를 `null`(미배정)로 만든다. 진행률과 실행 이력은 보존한다. 다음 주 재배정은 같은 작업에 새 `week_start`를 기록하며, 진행률 0%면 `todo`, 1~99%면 `partial`로 돌아간다.
- `base_plan_version`은 조정안을 만들 때의 사용자 계획 버전이다. 서버는 작업 배정·예상 시간·진행률·가용 시간이 바뀔 때마다 버전을 올린다.
- `pending` 동안 작업 배정은 기존 값이다(가용 시간 240분은 이미 기록됨). 승인하면 작업 4의 90분을 제외하여 남은 작업량이 165분이 된다. 거절하면 작업 배정만 유지되고, 가용 시간 240분과 `needs_adjustment` 상태는 남는다. 가용 시간을 되돌리려면 별도로 `POST /availability/2026-11-23/undo`를 호출한다.
- 마감·우선순위·범위 변경은 확장 항목이다. 현재 액션으로 표현할 수 없는 변경은 B2가 적용 완료로 안내하지 않는다. 승인 후 되돌리기는 아래 [재계획 되돌리기](#post-proposalsidrevert-초안)를 따른다.
- 요청: `reason`(필수), `changes`(1개 이상, 적은 순서대로 적용), `week_start`(영향을 계산할 주, 생략 시 이번 주). 같은 작업에 여러 액션을 넣을 수 있다(예: `postpone` 후 `assign_week`). 액션에 필요 없는 필드나 정의되지 않은 필드를 보내면 `422`다.
- 대상 작업이 없거나 다른 사용자 소유면 `404`, `done`·`skipped` 작업이면 `409` `{"detail":"완료했거나 건너뛴 작업은 조정할 수 없습니다."}`.
- `impact.after_proposal`은 승인 시와 같은 규칙으로 변경을 적용한 사본으로 계산한다. 다른 주에서 이 주로 옮겨 오는 작업도 반영한다.
- 조정안 조회·승인·거절·이력은 다른 사용자 소유면 `404` `{"detail":"조정안을 찾을 수 없습니다."}`. 버전 충돌로 승인하지 못한 조정안은 `pending`으로 남는다.

#### B2-06 채팅 재계획 연동

- 명시적인 절대 가용 시간(시간+분 포함)은 즉시 기록한다. “시간이 반으로 줄었어”, “2시간 줄었어”는 기존 확정값으로 후보를 계산하고 절대값 재입력을 요청한다. 미확정·모호한 값은 저장하지 않는다. 실행 기록과 가용 시간의 복합 발화는 기존 원자적 처리 경로를 유지한다.
- 자동 추천은 실제 가용 시간을 초과할 때만 미착수 작업을 보류한다. Mock/복합 발화는 마감과 작업량 기반 규칙을 사용하고 Real 단일 요청은 LLM 후보 ID를 검증한다. 이번 주 마감 작업은 다른 후보로 해소 가능하면 보호한다. 불필요한 보류, 타인 작업, 진행 중 작업 및 오래된 스냅샷은 허용하지 않는다. 우선순위는 현재 DB에 저장되지 않으므로 추측하지 않는다.
- “논문 읽기 다음 주로 옮겨줘”와 같은 요청은 활성 목표의 `assign_week` 조정안으로 처리한다. 대상 주의 확정 가용 시간·부하·학기 범위·마감 주차를 검증하고, 카드의 `week_start` 및 `impact`는 대상 주 기준으로 표시한다. 기존 주의 부하 변화는 `reason`에 추가한다. 일별 시간 충돌까지 검증하지는 않는다. 학기 기간 변경 시 계획 버전을 올려 기존 조정안을 무효화한다.
- “다른 조정안 보여줘”는 현재 대화의 최신 대기 중인 자동 추천을 기준으로, 기존 후보 중 적어도 하나를 제외한 다른 보류 조합을 서버에서 탐색한다. 가능한 대안만 별도 카드로 반환하며 이전 카드 역시 선택 가능하다. 한 안을 승인하면 계획 버전이 변경되므로 다른 안은 승인 시 409로 차단된다. 탐색은 제한된 휴리스틱이며 모든 조합을 열거하지 않는다.
- 직전 응답의 단일 재계획 카드와 대화의 조정안 참조가 일치하면 “그렇게 해줘”, “그대로 둘게” 등 명시적 동의/거절을 기존 B1 승인·거절 로직으로 처리한다. 복합 응답 또는 다른 후속 질문이 함께 있으면 일반 동의 표현만으로 승인하지 않고 명시적 “조정안 승인해줘” 또는 카드 버튼을 사용한다. 대화 저장과 승인 적용은 하나의 트랜잭션이며 오래된 안은 409, 반복 승인·거절은 중복 적용하지 않는다. 기존 승인·거절·되돌리기 API 및 UI 데이터 구조는 유지한다.

### 조정안 승인·거절 및 변경 이력

| 요청 | 요청 본문 | 성공 응답 예시 |
| --- | --- | --- |
| `POST /proposals/12/approve` | `{}` | `200` `{"id":12,"status":"approved"}` |
| `POST /proposals/12/reject` | `{}` | `200` `{"id":12,"status":"rejected"}` |

- 승인 시 현재 계획 버전과 `pending` 상태를 함께 확인한다. 일치하면 작업 변경, 계획 버전 증가, 변경 이력 추가, 조정안 상태 변경을 한 트랜잭션으로 처리한다.
- 버전이 다르면 `409`와 `{"detail":"계획이 바뀌어 새 조정안이 필요해요."}`를 반환한다. B2는 최신 값으로 새 조정안을 만든다.
- 같은 승인(또는 거절)을 다시 보내면 최초 처리 결과를 `200`으로 반환한다. 이미 거절한 조정안을 승인하거나 그 반대를 요청하면 `409`와 `{"detail":"이미 처리한 조정안입니다."}`다.

승인 후 `GET /proposals/12/logs` 응답 예시(`200`). `kind`는 승인 반영이면 `apply`, 되돌리기면 `revert`다.

```json
[
  {"id":1,"proposal_id":12,"kind":"apply","task_id":4,"field":"status","before":"todo","after":"postponed","created_at":"2026-11-23T05:30:00Z"},
  {"id":2,"proposal_id":12,"kind":"apply","task_id":4,"field":"week_start","before":"2026-11-23","after":null,"created_at":"2026-11-23T05:30:00Z"}
]
```

### POST /proposals/{id}/revert (초안)

승인한 조정안을 [재계획 되돌리기]로 원래대로 돌린다(`docs/AIMO-S03-policy.md` 12번). 요청 본문은 `{}`다.

| 조정안 상태 | 조건 | 결과 |
| --- | --- | --- |
| `approved` | 현재 계획 버전 = 승인 직후 버전 | `200` `{"id":12,"status":"reverted"}`. 변경 전 작업 값 복원, 계획 버전 증가, 되돌리기 이력 추가를 한 트랜잭션으로 처리한다 |
| `approved` | 승인 이후 진행률·배정·가용 시간 등이 바뀌어 버전이 다름 | `409` `{"detail":"승인 이후 계획이 바뀌어 되돌릴 수 없어요. 최신 계획을 확인해 주세요."}`. 아무것도 바꾸지 않는다 |
| `reverted` | 같은 요청 재전송 | 최초 처리 결과를 `200`으로 반환한다 |
| `pending` · `rejected` | — | `409` `{"detail":"승인된 조정안만 되돌릴 수 있어요."}` |

- 서버는 승인할 때 승인 직후의 `plan_version`을 조정안의 `approved_plan_version`에 저장하고, 되돌리기 요청 시 현재 버전과 비교한다. 응답에는 노출하지 않는다.
- 되돌리기 이력은 같은 `proposal_id`로 `kind: "revert"`를 붙여 남기고, 승인 이력을 나중 것부터 `before`/`after`를 바꿔 기록한다. 위 예시를 되돌리면 다음 이력이 추가된다.

```json
[
  {"id":3,"proposal_id":12,"kind":"revert","task_id":4,"field":"week_start","before":null,"after":"2026-11-23","created_at":"2026-11-23T05:40:00Z"},
  {"id":4,"proposal_id":12,"kind":"revert","task_id":4,"field":"status","before":"postponed","after":"todo","created_at":"2026-11-23T05:40:00Z"}
]
```

- 되돌린 조정안(`reverted`)은 다시 승인할 수 없다(`409`). 다시 적용하려면 새 조정안을 만든다.
- 프론트는 ReplanCard의 승인 결과 영역에 [되돌리기]를 표시하고, `409`면 버튼을 비활성화한 뒤 최신 계획을 다시 조회한다.

## POST /chat 응답 계약(초안)



### GET /proposals (전체 변경 이력)

설정 화면의 "전체 변경 이력"과 운영 요건 "승인된 계획 변경의 성공·실패 이력 조회"용이다. 조정안 하나의 이력만 볼 때는 `GET /proposals/{id}/logs`를 쓴다.

- 내 조정안을 최신순(`id` 내림차순)으로 반환한다. 다른 사용자 조정안은 포함하지 않는다.
- `status`(선택): `pending`·`approved`·`rejected`·`reverted` 중 하나로 거른다. 다른 값이면 `422`.
- `limit`(선택): 1~100, 기본 50. 범위를 벗어나면 `422`.
- 항목: `id`, `status`, `week_start`, `reason`, `changes`(조정안 생성 때 보낸 그대로), `created_at`, `decided_at`(승인·거절 시각, `pending`이면 `null`), `logs`, `tasks`.
  - `logs`: `GET /proposals/{id}/logs`와 같은 형식으로 오래된 순이다. 승인 전이거나 거절한 조정안은 `[]`. 되돌린 조정안은 `apply` 뒤에 `revert` 이력이 붙고, 되돌린 시각은 `revert` 이력의 `created_at`이다.
  - `tasks`: `changes`·`logs`가 가리키는 작업의 `{id, title}`이다. 보관한 작업도 제목을 보여준다.
  - `can_revert`: 지금 `POST /proposals/{id}/revert`가 성공하는지다. `approved`이고, 승인 이후 계획 버전이 그대로이며, 바꾼 작업 중 보관한 것이 없을 때만 `true`다. 승인 뒤 다른 조정안 승인·작업 변경 등으로 계획이 바뀌면 `false`가 되므로, 보통 가장 최근에 승인한 조정안 하나만 `true`다. 프론트는 `false`면 [되돌리기]를 비활성화한다. 목록을 받은 뒤 계획이 바뀔 수 있으므로 `409`도 계속 처리한다.

응답 예시 (`200`)

```json
[
  {
    "id":12,"status":"reverted","week_start":"2026-11-23","reason":"이번 주 가용 시간이 줄어 발표 초안을 다음 주로 옮겨요.",
    "changes":[{"task_id":4,"action":"assign_week","week_start":"2026-11-30"}],
    "created_at":"2026-11-23T05:20:00Z","decided_at":"2026-11-23T05:21:00Z",
    "logs":[
      {"id":1,"proposal_id":12,"kind":"apply","task_id":4,"field":"week_start","before":"2026-11-23","after":"2026-11-30","created_at":"2026-11-23T05:21:00Z"},
      {"id":2,"proposal_id":12,"kind":"revert","task_id":4,"field":"week_start","before":"2026-11-30","after":"2026-11-23","created_at":"2026-11-23T05:40:00Z"}
    ],
    "tasks":[{"id":4,"title":"발표 초안"}],
    "can_revert":false
  }
]
```

### 현재 구현 범위 — AI·서비스 백엔드 기본 연동

- `POST /chat`은 인증된 사용자의 메시지를 처리한다.
- `conversation_id`가 생략되거나 `null`이면 새 대화를 생성한다.
- 기존 대화는 인증된 사용자의 소유권을 검증한 뒤 사용한다.
- `message`는 비어 있거나 공백으로만 구성될 수 없다.
- 사용자 ID는 인증 토큰에서 가져오며 요청 본문이나 LLM의 도구 인자로 받지 않는다.
- 동일 대화의 최근 메시지 최대 10개를 오래된 순서대로 LLM에 전달한다.
- 실제 서비스 연동 도구는 현재 `get_weekly_tasks`만 지원한다.
- 작업 데이터는 서비스 백엔드의 `TaskOut` 스키마를 사용하고, 남은 작업량은 기존 `planning_service`의 계산 규칙을 따른다.
- 주차 계산은 Asia/Seoul 기준 날짜를 사용한다.
- 사용자 메시지와 AI 응답은 하나의 트랜잭션으로 저장한다.
- 현재 응답은 `application/json` 방식이며 `ui_blocks`는 빈 배열이다.
- 목표 저장, 로드맵 저장, 실행 기록 변경, 재계획 적용, 장기 기억, 동적 UI 카드 및 SSE 스트리밍은 후속 연동 대상이다.

현재 요청 예시:

```json
{
  "conversation_id": null,
  "message": "이번 주 할 일 알려줘"
}
```

현재 응답 예시:

```json
{
  "conversation_id": 1,
  "message_id": 2,
  "content": "이번 주 전체 예상 작업량은 300분이고 남은 작업량은 255분이에요.",
  "ui_blocks": []
}
```

오류 응답:

| 상태 코드 | 발생 조건 |
| --- | --- |
| 401 | 인증 토큰 누락 또는 인증 실패 |
| 404 | 대화가 없거나 다른 사용자의 대화에 접근 |
| 422 | 잘못된 요청 데이터 |
| 500 | 내부 처리 또는 대화 저장 실패 |
| 502 | LLM 요청 또는 응답 처리 실패 |
| 503 | AI 실행 모드 설정 오류 |

아래의 학기 카드, 목표 카드, action, 첫 AI 메시지, 재계획 카드, 캐릭터 상태 및 SSE 응답 계약은 후속 기능 연동을 위한 설계이며 현재 기본 연동에서 모두 지원하는 것은 아니다.



프론트는 `POST /chat`에 사용자 메시지를 보낸다. `conversation_id: null`이면 새 대화를 시작하고, 기존 대화에서는 서버가 반환한 정수 ID를 보낸다.

```json
{"conversation_id":7,"message":"이번 주에는 4시간만 쓸 수 있어. 계획을 조정해 줘."}
```

### 기본 응답 — application/json

MVP 기본 방식이다. B2는 답변과 UI 블록을 함께 반환한다. 카드가 없으면 `ui_blocks`는 `[]`다.

```json
{
  "conversation_id":7,
  "message_id":31,
  "content":"이번 주 가용 시간을 4시간으로 기록했어요. 90분짜리 작업 하나를 미루면 남은 작업은 165분이에요. 이대로 조정할까요?",
  "ui_blocks":[{"type":"replan_card","ref":{"proposal_id":12}}],
  "mascot":{"state":"adjust"}
}
```

- `message_id`는 저장된 AI 응답 메시지의 ID다. 대화를 다시 열면 `GET /conversations/7/messages`가 같은 `content`와 `ui_blocks`를 반환한다.
- `replan_card`는 저장된 `pending` 조정안을 가리킨다. 프론트는 `GET /proposals/12`로 상태·예상 영향을 읽어서 표시한다. 승인·거절 후에는 같은 ID를 다시 조회한다.
- `mascot`은 캐릭터 상태 키를 담는 선택 필드다. 캐릭터 반응이 없으면 생략하거나 `null`이다. 값은 위 `mascot.state` 목록을 따른다.
- 변경안: 저장 전 학기·목표 초안은 각각 `semester_card`, `goal_card`의 `ref`에 표시용 데이터를 담는다. 실제 저장 후 동일한 `draft_id`의 `saved` 카드와 생성된 ID를 반환한다. 기존 단건 조회용 `goal_card`(`goal_id`)도 유지한다. 자세한 형식과 승인 절차는 아래 온보딩 계약을 따른다.

| `ui.type` | `ref` 예시 | 프론트가 조회할 데이터 |
| --- | --- | --- |
| `semester_card` (신규 초안) | `{"draft_id":"s-7f3a","status":"pending","mode":"create","semester_id":null,"name":"2026 겨울방학","start_date":"2026-12-21","end_date":"2027-02-28"}` | `ref` 직접 표시; 최신 상태는 초안 조회 |
| `goal_card` (신규 초안) | `{"draft_id":"d-7f3a","status":"pending","goals":[...]}` | `ref` 직접 표시; 최신 상태는 초안 조회 |
| `goal_card` (확정 결과, 신규 초안) | `{"draft_id":"d-7f3a","status":"saved","goal_ids":[12]}` | `GET /goals/12` 등 |
| `goal_card` (기존 단건) | `{"goal_id":1}` | `GET /goals/1` |
| `roadmap` | `{"goal_id":1}` | `GET /goals/1/roadmap` |
| `task_card` | `{"task_id":2}` 또는 실행 기록 성공 시 `{"task_id":2,"progress_event_id":6}` | `GET /tasks/2` |
| `replan_card` | `{"proposal_id":12}` | `GET /proposals/12` |
| `memory_panel` | `{}` | `GET /memories` |
| `review_panel` | `{"week_start":"2026-11-23"}` | `GET /reviews/weekly?week=2026-11-23` |
| `calendar_view` | `{"view":"week","start":"2026-11-23"}` | `GET /calendar?view=week&start=2026-11-23` |

### 대화형 온보딩 계약 (신규 초안)

기존 JSON 채팅을 확장한다. 별도 `/start` 페이지 없이 채팅이 학기 확인 → 목표 질문 → Planner → 초안 확인으로 이어진다. B2는 LLM으로 정보를 수집하고, B1 서비스가 상태·권한·날짜·부하·저장을 검증한다. 현재 `ChatRequest`, `UiBlockType`, 서비스 함수에는 아래 신규 계약의 구현이 필요하다.

#### POST /chat/start — 첫 AI 메시지 및 후속 질문

```json
{"conversation_id":null,"request_id":"4df579bf-bca5-4fce-a218-f7c07bb77318"}
```

- `conversation_id`는 기존 대화 ID 또는 `null`(새 대화)이다. `request_id`는 프론트가 진입 요청마다 생성하는 UUID로, 네트워크 재시도 때 동일한 값을 사용한다. B1에서 사용자·요청 ID 단위 중복 처리를 보장한다(신규 계약; 저장 방식은 후속 합의). 화면 렌더링마다 새 대화를 생성하지 않는다. 프론트는 기존 대화 목록/선택 ID를 먼저 확인한다.
- 학기 없음: AI가 학기 이름·시작일·종료일을 묻는다. 정보가 유효하고 확인이 필요한 경우 기존 정보를 카드로 제시한다. 기존 학기·목표가 유효하고 재확인 사유가 없으면 추가 질문을 강제하지 않는다.
- 목표 달성 직후 또는 이후 첫 접속/대화, 학기 종료 후 첫 접속/대화에서 미처리 재확인 사유를 검사한다. 여러 사유가 동시에 있으면 학기 종료를 우선하고 한 질문으로 합칠 수 있다. `OnboardingFollowup`과 실제 assistant 메시지를 함께 저장하며 동일 이벤트에 반복 질문하지 않는다. 진행 중인 다른 목표는 유지한다.
- 이미 질문을 저장했거나 확정 대기 중이면 기존 메시지/초안 상태를 이용하고 중복 인사·카드를 생성하지 않는다. 다른 대화에 미처리 질문이 있는 경우 기존 대화로 이어갈 수 있게 한다. 일반 `/chat` 요청에서도 동일한 상태 검사를 사용한다.
- 응답은 `200`과 `{"conversation_id":31,"assistant_message":...}`이다. 새로 생성한 또는 재시도로 동일하게 반환하는 메시지는 기존 `ChatResponse` 형식이고, 새로 표시할 메시지가 없으면 `assistant_message:null`이다. 첫 메시지는 가짜 사용자 발화 없이 실제 assistant 메시지로 저장한다. 기존 대화는 소유권을 검증한다.

```json
{
  "conversation_id":31,
  "assistant_message":{
    "conversation_id":31,
    "message_id":80,
    "content":"안녕! 이번 학기가 언제부터 언제까지인지 알려줄래?",
    "ui_blocks":[]
  }
}
```

#### POST /chat — 명시적 action

기존 `conversation_id`와 비어 있지 않은 `message`는 유지한다. 선택 필드 `action`이 없으면 기존 자연어 채팅을 수행한다. action은 기존 대화 ID와 서버 초안 ID를 필요로 한다. 버튼은 메시지 문구와 독립적으로 action을 전달하고, B2는 LLM 분류를 거치지 않고 지정된 action을 처리한다.

```json
{
  "conversation_id":31,
  "message":"이대로 확정할게",
  "action":{"type":"confirm_goal_draft","draft_id":"d-7f3a"}
}
```

| `action.type` | 추가 필드 | 처리 |
| --- | --- | --- |
| `confirm_semester_draft` | `draft_id` | 서버 학기 초안 검증 후 생성·수정 또는 재사용 확정 |
| `confirm_goal_draft` | `draft_id` | 서버 목표·계획 초안 검증 후 전체 일괄 저장 |
| `revise_semester_draft` | `draft_id`, `changes` (`name?`, `start_date?`, `end_date?`) | 카드 수정값을 검증해 새 초안을 발급하고 다시 확인 요청 |
| `revise_goal_draft` | `draft_id` | 기존 Goal Setting 수정 흐름으로 복귀; 수정 내용은 `message` 및 후속 대화로 수집 |
| `reject_onboarding_draft` | `draft_id` | 초안 취소; 업무 데이터는 변경하지 않음 |

- 수정이 유효하게 접수되면 기존 초안을 `superseded`로 닫고 다시 생성한 초안에는 새 `draft_id`를 발급한다. 취소 시 `rejected`로 닫는다. 유효하지 않은 수정 요청은 기존 초안을 닫지 않는다.
- `message`는 사용자 대화 기록으로 저장하되, 확정의 기준은 action과 서버 초안이다. MVP에서는 카드의 명시적 확정 action만 실제 저장을 일으킨다. 자연어로 확정 의사를 말하면 카드를 안내하며 임의 저장하지 않는다. 기존 재계획 승인 정책에는 영향을 주지 않는다.
- `changes`는 학기 초안 수정에만 사용하며, `null` 및 허용되지 않은 필드는 `422`다. 목표·계획 payload, 사용자 ID, 학기 ID를 확정 요청에서 다시 받지 않는다. 카드 표시 내용을 조작해도 저장에는 서버의 검증된 원본을 사용한다.

#### semester_card — 학기 정보 확인

AI가 대화로 `name`, `start_date`, `end_date`를 수집한다. 연도 없는 두 날짜의 기간은 오늘 기준 아직 종료되지 않은 가장 가까운 기간으로 추정하고, 두 자리 연도는 20xx로 해석한다. 모호하거나 불가능한 날짜는 다시 묻는다. 추정 날짜도 학기 카드에서 확인한 후에만 확정한다. 프론트는 날짜 입력 컨트롤 및 [수정] [확정]을 제공한다. 수정 내용은 `revise_semester_draft`로 먼저 검증받고 새 카드에서 확정한다.

```json
{
  "type":"semester_card",
  "ref":{
    "draft_id":"s-7f3a",
    "status":"pending",
    "mode":"create",
    "semester_id":null,
    "name":"2026 겨울방학",
    "start_date":"2026-12-21",
    "end_date":"2027-02-28"
  }
}
```

- `mode`: `create`(신규), `update`(기존 학기 수정), `reuse`(기존 학기 확인). 신규이면 `semester_id:null`, 나머지는 실제 학기 ID다. `mode`는 서버가 결정한다. 기존 기간 변경은 `PATCH /semesters/{id}`의 영향 검증을 유지한다.
- 저장 또는 재사용 확정 후에는 같은 `draft_id`로 `{"type":"semester_card","ref":{"draft_id":"s-7f3a","status":"saved","semester_id":2}}`를 반환하고 목표 질문으로 연결한다. 학기 카드 확정 후 현재 학기가 변경되었으면 이전 학기의 목표 초안은 그대로 확정하지 않는다.

#### goal_card — 목표·마일스톤·주간 작업 확인

Goal Setting과 Planner의 결과를 합쳐 검증한다. 여러 목표는 하나의 카드에서 검토한다. `goals[]`는 비어 있지 않은 기존 `GoalCreate` 객체 배열이다. 목표별 `milestone_index`는 각각 자기 `milestones` 배열의 0-based 인덱스다. 우선순위는 저장 필드가 아닌 별도 `metadata`(선택)의 계획용 참고 정보로만 전달한다. `metadata.priorities`가 있으면 `goals`와 같은 순서·길이를 사용하며 값은 표시용 문자열 또는 `null`이다.

```json
{
  "type":"goal_card",
  "ref":{
    "draft_id":"d-7f3a",
    "status":"pending",
    "semester_id":2,
    "goals":[{
      "title":"토익 800점",
      "description":null,
      "completion_criteria":"공식 성적표 800점 이상",
      "deadline":null,
      "milestones":[{"title":"현재 실력 확인","month_index":1,"completion_criteria":"진단 모의고사 1회 응시"}],
      "tasks":[{"title":"LC 모의고사 1회","est_minutes":90,"done_criteria":"1회분 풀고 오답 표시","milestone_index":0,"week_start":"2026-12-21"}]
    }]
  }
}
```

- 목표·마일스톤·작업은 확정 전 업무 테이블에 저장하지 않는다. `OnboardingDraft`에 검증된 원본과 학기 스냅샷·계획 버전을 저장한다. 카드와 대화 상태도 영속 저장한다. 명확한 가용 시간 보고는 별개로 즉시 기록한다.
- 기존 작업과 새 목표 전체의 작업량을 주차별로 합산하여 검증한다. `weekly_available_minutes`를 실제 주차의 `available_minutes`로 변환하고 `PUT /availability`와 동일한 B1 규칙(`source=chat`)을 적용한다. 불명확한 주차는 질문하며, AI 추정치를 확정값으로 저장하지 않는다. 가용 시간이 없다면 검증 불가를 표시하고, 계획 확정의 전제나 제약이 바뀌면 재검토한다. 기본 패턴·지난주 제안값 정책은 기존 규칙을 유지한다.
- 확정 시 B1은 최신 학기·기간·계획 버전·부하를 검증한다. 목표 여러 개와 마일스톤·작업, 초안의 `saved` 상태 및 실제 ID 기록을 하나의 트랜잭션으로 저장한다. 기존 `create_goal()`의 단일 목표 트랜잭션을 반복 호출하지 않고 내부 저장 로직을 재사용하는 일괄 서비스를 추가한다. 같은 초안 재확정에는 최초 결과를 반환한다.
- 성공 응답은 `200`의 기존 ChatResponse 형식이다. `goal_ids`는 초안의 `goals[]` 순서를 따른다. 프론트는 같은 `draft_id`의 기존 카드를 확정됨으로 갱신하고 목표 목록·로드맵·주간 작업·부하를 다시 조회한다. `roadmap`은 목표별로, `task_card`는 표시가 필요한 실제 작업 ID로 반환할 수 있다.

```json
{
  "conversation_id":31,
  "message_id":85,
  "content":"목표와 첫 계획을 저장했어요.",
  "ui_blocks":[
    {"type":"goal_card","ref":{"draft_id":"d-7f3a","status":"saved","goal_ids":[12]}},
    {"type":"roadmap","ref":{"goal_id":12}},
    {"type":"task_card","ref":{"task_id":43}}
  ]
}
```

#### GET /conversations/{id}/drafts/{draft_id} — 최신 초안 상태 조회

새로고침 후 과거 메시지 카드의 상태는 서버 초안에서 확인한다. `200` 응답은 다음 형식이다. `result`는 확정 전 `null`, 확정 후 `{"semester_id":2}` 또는 `{"goal_ids":[12]}`이다. `pending`인 경우에만 확인 버튼을 활성화하며, 조회 실패 시에는 비활성화한다. 카드 표시용 과거 payload는 메시지에 있으므로 이 API에서 다시 내려줄 필요는 없다.

```json
{"draft_id":"d-7f3a","kind":"goal","status":"saved","result":{"goal_ids":[12]}}
```

#### 온보딩 오류 및 재시도

| 상태 | 처리 |
| --- | --- |
| 401 | 인증 필요 |
| 404 | 다른 사용자 소유 또는 존재하지 않는 대화/초안/학기 |
| 409 | 이미 대체·취소된 초안, 학기 범위 충돌, 상태 버전 충돌 또는 다시 검토가 필요한 현재 상태. 저장하지 않음 |
| 422 | 잘못된 action, 필드·날짜·초안 종류·참조 값 |
| 500 / 502 / 503 | 저장·AI 처리 실패 또는 실행 모드 설정 오류 |

- 학기나 주차별 부하가 변경되어 계획 재확인이 필요하면 확정을 하지 않는다. 새 초안을 생성할 수 있으면 `200`과 새 `pending` 카드(이전 초안 `superseded`)를 반환하고, 생성할 수 없으면 `409`로 안내한다. 학기 수정의 영향 항목이 필요한 `409`는 기존 `affected` 오류 형식을 유지한다.
- 동일한 `saved` 초안에 동일 종류의 확정 action을 재전송하면 새 목표를 만들지 않고 최초 결과 ID로 `200`을 반환한다. 메시지 전달 실패 후에도 초안의 상태와 결과를 조회하여 복구한다. 실제 저장 결과를 확인하기 전 성공 응답을 만들지 않는다.
- 대화 상태 및 초안 저장은 `data-model.md` 7.1~7.3을 따른다. `AI_MODE=mock`도 동일한 action·카드·상태 계약을 사용한다. Mock 모드에서 실제 저장을 하지 않았다면 실제 ID나 저장 성공을 가장하지 않는다. 새 API와 스키마는 아직 설계안이다.

### 선택 응답 — text/event-stream

F와 B2가 스트리밍을 활성화한 경우 프론트는 `Accept: text/event-stream`으로 요청한다. 기본 JSON 요청은 `Accept: application/json`을 사용한다.

```text
event: delta
data: {"text":"이번 주 작업을 조정하는 안을 만들었어요."}

event: ui
data: {"type":"replan_card","ref":{"proposal_id":12}}

event: mascot
data: {"state":"adjust"}

event: done
data: {"conversation_id":7,"message_id":31}

```

- F는 `delta.text`를 순서대로 이어 붙이고 `ui`를 받을 때마다 `ui_blocks`에 추가한다. `done`을 받으면 해당 응답이 완료된다.
- `mascot`(JSON 필드·SSE 이벤트 공통)은 상태가 바뀌는 순간에만, 응답당 최대 1번, 기록·지급 같은 도구 호출이 성공한 뒤에만 보낸다. 대기(`thinking`)·빈 화면(`idle`)·오류(`error`)처럼 프론트가 스스로 아는 상태는 서버가 보내지 않는다. 상황별 의미와 포즈는 `docs/character-guide.md`를 따른다.
- 스트림을 연 뒤 실패하면 `error` 이벤트의 데이터로 `{"detail":"응답을 완료하지 못했습니다."}`를 보내고 종료한다. 실패한 동작을 완료로 표시하지 않는다.
- 학교 AI API 연동 시에는 전체 응답을 한 번에 받는 JSON 방식부터 검증한다. 학교 API의 스트리밍 지원 여부와 F·B2 합의에 따라 선택 방식을 활성화한다.


### 통합 채팅 피드백 반영

- 목표 기한 질문에 학기 종료 표현, 두 자리 연도, 학기 내에서 유일한 연도 없는 날짜를 해석한다. 해석된 날짜는 목표 카드에서 확인한다. 해당 학기 정보가 목표 설정 모델에도 전달된다.
- 통합 목표·계획 생성 전에 계획 대상 주차의 확정 가용 시간을 조회한다. 누락 또는 미확정 주차만 순서대로 질문하며 확정된 0분은 누락으로 취급하지 않는다. 해당 질문 이후의 명시적 시간 응답은 그 주의 가용 시간으로 기록하며, 기존 목표 후보를 유지한 채 계획 생성을 재개한다. 가용 시간 저장은 계획 확정과 별개다. 기존 확정값의 동시 변경을 덮어쓰지 않는다. 계획의 실제 저장에는 기존 카드 확정 action이 필요하다.
- `목표 추가하고 싶어`, `못 했어`, `계획 조정해 줘`, `이번 주 회고하기` 단축 문구를 지원한다. 대상 없는 미수행 보고는 작업을 변경하지 않고 대상을 확인한다. `뭘 확인해?`, `계획 짜줘`는 수집된 목표 정보를 유지하며 누락된 정보를 안내하거나 재시도한다.
- 주간 회고 narrative와 기억 CRUD는 기존 서비스 계약을 유지한다. 저장된 회고는 역사적 기록이며 회고 화면의 현재 선호 및 확인된 추론은 구분한다. 새 마이그레이션은 없다.
