# 개발 로드맵 · 구현 현황

> 다른 문서는 **목표 설계**를 기준으로 쓰였다. 무엇이 실제로 구현돼 있는지는 이 문서의 **구현 현황**이 기준이다.
> 기능을 구현·완료하면 이 문서와 `docs/api-spec.md`의 상태를 같은 PR에서 갱신한다.

## 개발 단계 (Phase)

| Phase | 내용 | 완료 결과 |
|---|---|---|
| 0 공동 설계·준비 | MVP 확정, GitHub, DB 구조, API 계약 | 공통 설계 문서 |
| 1 개발 기반·채팅 연결 | F/B1/B2 병렬 개발 → **J-01** 통합 | 프론트에서 서버를 호출하고 AI 응답이 표시됨 |
| 2 목표 설정 | 채팅, 맥락 조회, 목표 초안, 승인, 목표 카드·DB 저장 | "포트폴리오를 만들고 싶어"가 확정 목표로 연결됨 |
| 3 로드맵·주간 계획 | 목표 분해, 작업 생성, 시간 검증, 로드맵 탭 | 입력이 주간 작업과 로드맵으로 연결됨 |
| 4 실행 기록 | 자연어 완료·부분 완료·미루기, 시간·일정 제약 계산 | 실행 상태가 DB에 기록되고 다음 대화에 반영됨 |
| **5 재계획 에이전트** | 변화 인식, 조정안 생성, 영향 검증, 승인·거절·적용, 변경 이력 | **핵심 마일스톤** — 대화 → 계획 → 실행 → 재계획 E2E가 작동 |
| 6 기억·습관·회고 | 명시적 기억, 최소 습관 패턴, 기억 관리, 기록 기반 주간 회고 | 선호와 기록이 이후 계획에 반영됨 |
| 7 다람쥐·도토리·UI 완성 | 캐릭터, 기본 보상, 반응형 최적화 | 성취 보상과 캐릭터 반응이 동작 |
| 8 테스트·배포·최종 시연 | 보안, 기능 검증, 실제 배포, 시연 시나리오 | 하나의 완성된 사용자 여정을 시연 가능 |

첫 번째 목표는 **Phase 5까지** 완성하는 것이다. 여기까지 구현하면 AIMO의 핵심 차별점(*대화 → 계획 → 실행 → 재계획*)을 보여줄 수 있다. 전체 경험을 보여주려면 Phase 6~7의 기본 기능도 이어서 완성한다.

개발 순서(작업 ID): S-01 공통 설계 → F-01·B1-01·B2-01 병렬 → F-02·B1-02·B2-02 → **J-01** → F-03·B1-03·B2-03 → **J-02** → F-04·B1-04·B2-04 → **J-03** → F-05·B1-05·B2-05 → **J-04** → J-05 기억·회고 → J-06 도토리·캐릭터 → J-07 배포·E2E. (상세는 `docs/team.md`의 통합 체크포인트)

## MVP 기능 우선순위

| 기능 | 구현 수준 | 우선순위 |
|---|---|---|
| 회원·학기 관리 | 로그인, 학기 기간 설정 | P0 |
| AI 채팅 | 대화 기록·맥락 유지·스트리밍 응답 | P0 |
| 목표 설정 | 자연어 입력 → 확인 질문 → 목표 저장 | P0 |
| 학기 로드맵 | 목표 → 월별 결과물 → 이번 주 작업 | P0 |
| 주간 계획 | 가용 시간 확인, 예상 작업량 검증 | P0 |
| 실행 기록 | 완료·부분 완료·미루기·사유 기록 | P0 |
| 재계획 | 추천안 생성 → 승인 → DB 변경 | P0 |
| 개인화 기억 | 직접 말한 선호 저장·수정·삭제 | P0 |
| 기본 회고 | 실제 실행 기록 기반 주간 요약 | P0 |
| 동적 UI | 목표·작업·재계획 카드, 로드맵 탭 | P0 |
| 습관 추론 | 반복 패턴 발견, 확인 후 적용 | P1 |
| 캘린더형 UI | 요청 시 주간 일정 확인 | P1 |
| 다람쥐·도토리 | 캐릭터 노출 및 기본 보상 | P1 |
| 고급 그래프 | 충분한 데이터로 추이 시각화 | P1 |

## 구현 현황

기준 시점: **공통 설계 이후 기능별 개발 진행 중.** 기능을 구현할 때마다 해당 행의 상태를 갱신하고, 비고에 PR/구현 위치 및 검증 결과를 적는다. 부분적으로 구현된 기능은 구현 범위와 남은 작업을 구분하여 기록한다.

현재 구현 범위: **백엔드 앱 기반(#12), 핵심 모델과 Alembic(#13), 인증(#14), 학기·목표 API(#17), 작업 API(#29), 가용 시간·부하 API(#31), 실행 기록 API(#32), 재계획 조정안 API(#33), 기억 API(#34), 개발용 시드(#35), 목표·마일스톤 수정 API(#36), 대화 저장(#48), `GET /me`(#50), 달성 확인(#52), 도토리 보상(#54), 주간 회고(#56), 재계획 되돌리기(#58), 보관/복원(#60), 대화 삭제(#62), 학기 수정(#64), 배포 설정·격리 테스트(#66), Supabase 연결·RLS(#77), Render 배포, 학기 리포트 수치(#96), 전체 변경 이력(#97), 학기 목록(#100), 되돌리기 가능 여부(#102), B2 AI API 연결(#24), 프론트(`apps/web`) 프로젝트·레이아웃 뼈대(#23), 채팅 UI·Mock `/chat`(#38).**

### 백엔드 서비스 (`apps/api`, B1)

| 영역 | 상태 | 비고 |
|---|---|---|
| FastAPI 앱·`/health`·CORS·설정 | 완료 | #12 — `app/main.py`, `config.py`, `db/session.py` (Alembic은 별도) |
| Supabase 프로젝트·DB 연결·Alembic | 완료 | #13 — Alembic 세팅·초기 마이그레이션. #77 — Supabase PostgreSQL 연결(Session pooler), 전체 마이그레이션 적용·저장 확인, 모든 테이블 RLS 활성화(새 테이블은 같은 마이그레이션에서 켜고 `tests/test_rls_migrations.py`가 검사) |
| 인증 (Supabase JWT 검증) | 완료 | #14 — `deps.get_current_user_id`, 첫 인증 시 `User` 생성. 실제 Supabase 프로젝트 토큰(ES256·JWKS)으로 검증 완료 — 정상 토큰 통과, 서명 변조·형식 오류 토큰 거부 |
| 현재 사용자 (`GET /me`) | 완료 | #50 — `{id, name}` |
| 학기(Semester) 관리 | 완료 | #17 — `POST /semesters`, `GET /semesters/current`. #100 — 학기 목록 `GET /semesters`(지난 학기 리포트 선택용). #64 — 학기 수정 `PATCH /semesters/{id}`(범위 벗어난 할 일은 `409` + `affected`) |
| 목표·마일스톤·작업 저장/조회, 로드맵 | 완료 | #17 — `POST /goals`, `GET /goals`, `GET /goals/{id}`, `GET /goals/{id}/roadmap`. #29 — `GET /tasks`, `GET /tasks/{id}`, `POST /goals/{id}/tasks`, `PATCH /tasks/{id}`. `feat/goal-edit` — `PATCH /goals/{id}`, `POST /goals/{id}/milestones`, `PATCH /milestones/{id}`. #52 — 달성 확인 `POST /milestones/{id}/complete`, `POST /goals/{id}/complete`. #60 — 보관/복원 `POST /{goals|milestones|tasks}/{id}/archive`·`/restore`(PR #21 초안 형식). #123 — 목표 대화 계획 시작일 `plan_start`(현재 이후 시작 주 지정, B2 연결 필요) |
| 실행 기록(완료·부분·미루기·건너뛰기) | 완료 | `feat/progress` — `POST/GET /tasks/{id}/progress`, corrections, undo. #54 — 도토리 지급·회수 연동 |
| 가용 시간·부하 계산, 고정 일정·캘린더 데이터 | 부분 완료 | `feat/availability` — `GET /load`, `PUT /availability`, confirm·undo, `GET/PUT /availability-pattern`. 고정 일정·캘린더는 시간표 입력 범위 결정 대기(open-decisions 4) |
| 재계획(조정안 → 승인/거절 → 이력) | 완료 | `feat/replan` — `POST/GET /proposals`, approve·reject·logs. S-03 시나리오 표 테스트 통과. #58 — 승인 후 되돌리기 `POST /proposals/{id}/revert`(PR #21 초안 형식). #97 — 전체 변경 이력 `GET /proposals`(최신순, 이력·작업 제목 포함, `status`·`limit`). #102 — 항목별 `can_revert` |
| 대화(Conversation/Message) 저장 | 완료 | #48 — `GET /conversations`, `GET /conversations/{id}/messages`, B2용 `conversation_service`(대화 시작·메시지 저장·최근 메시지·확인 중 조정안). #62 — `DELETE /conversations/{id}`. `/chat` 라우터는 B2 |
| 기억(Memory) | 완료 | `feat/memory` — `GET/PATCH/DELETE /memories`, confirm, B2용 `create_memory`·`list_usable_memories`. 습관 추론 기준은 미정(open-decisions 6) |
| 회고(Review) 수치 계산 | 완료 | #56 — `POST /reviews/weekly`, `GET /reviews/weekly?week=`. 실행일 기준 작업별 최신 기록 집계, B2용 `set_narrative`, 회고 도토리 3개. #96 — 학기 리포트 수치 `GET /reviews/semester`(학기 합계·주별 추이·목표·마일스톤 달성 수, 조회 시 계산). 학기 서술 저장은 미구현(B2 요청 시 추가) |
| 보상(Reward) · 멱등 지급 | 완료 | #54 — `GET /rewards`, 작업 완료 30분당 1개(정정·취소 시 회수), 마일스톤 10·목표 30 1회 지급. #56 — 주간 회고 3개. #112 — 먹이주기 `POST /rewards/feed`(원장 `feed` 거래, 잔액 음수 허용) |
| B2 도구용 서비스 함수 목록 | 완료 | #68 — `docs/b1-service-functions.md` (입력·반환·오류·승인 구분, 가짜 도구 대응표) |
| 개발용 시드(`/dev/seed`) · 핵심 시나리오 테스트 | 완료 | `feat/dev-seed` — 고정 시나리오(이번 주 기준), S-03 시나리오 테스트(`tests/test_proposals_api.py`) |
| 배포 (Render + Supabase) | 완료 | #66 — `render.yaml`(시작 시 마이그레이션, dev 경로 비활성, 시크릿은 대시보드). Render 서비스 `aimo-api`(`https://aimo-api-dtho.onrender.com`, API 문서 `/docs`): `main`에 머지하면 자동 배포되고 시작할 때 `alembic upgrade head`가 적용된다. 확인: `/health` 200, 토큰 없는 요청 401, `/dev/*` 404. #89 마이그레이션 3개 Supabase 적용 확인, `ENABLE_INTEGRATED_CHAT=true` 설정(2026-12-17). `CORS_ORIGINS`는 Vercel 배포 전까지 `http://localhost:3000` |

### AI 백엔드 (`apps/api/app/agents/`, B2)


| 영역 | 상태 | 비고 |
|---|---|---|
| BAZE AI API 연결 (B2-01) | 완료 (로컬 검증) | OpenAI Python SDK 및 Responses API를 사용하여 GPT-5.2 텍스트 응답 검증. `agents/llm_client.py` |
| AI 호출 예외 처리 | 완료 | 인증 실패, 시간 초과, 연결 실패, 요청 한도 초과, 잘못된 요청, 빈 응답 및 기타 API 오류 처리 |
| Mock AI 및 실행 모드 전환 | 완료 | `agents/mock_llm.py`, `agents/llm_provider.py`. AI_MODE를 통한 mock/real 전환 및 기본 Mock 적용 |
| AI API 자동화 테스트 | 완료 | `apps/api/tests/`. 실제 API 호출을 차단한 상태에서 pytest 테스트 16개 통과 |
| 공통 서버 설정 연동 | 연동 대기 | B1의 `app/config.py` 및 공통 의존성 구성과 통합 필요 |
| 도구 호출 기본 구조 (Function Calling) | 미구현 | BAZE API 및 모델의 지원 기능 추가 검증 필요 |
| 구조화된 응답 (Structured Outputs) | 미구현 | Pydantic 기반 AI 응답 검증 예정 |
| 목표 해석·로드맵 생성 | 미구현 | |
| 실행 발화 해석·재계획안 생성 | 미구현 | |
| 기억 활용·회고 서술 | 미구현 | |


### 프론트엔드 (`apps/web/`, F)

| 영역 | 상태 |
|---|---|
| Next.js 프로젝트·기본 레이아웃·채팅 UI | 완료 — 프로젝트 초기화·디자인 토큰·레이아웃 뼈대(헤더·탭·채팅/레일/패널 전환·모바일)(#23). 채팅 UI(메시지·입력 중 표시·실패 다시 보내기·한글 조합 Enter·스크롤·빠른 칩)와 Mock `/chat`(#38). 채팅 온보딩(B2 통합 채팅 연동): 최근 대화 이어보기(`GET /conversations`·`/messages`), 첫 질문(`POST /chat/start`), 학기 확인 카드(수정·확정·취소), 목표 확인 카드(목표·단계·주간 작업·주별 시간, 가용 시간 입력 `PUT /availability`, 확정·다시 작성), 초안 상태에 따른 버튼 잠금과 409 안내. B2 브랜치 서버(임시 SQLite, AI mock)로 학기→목표→확정→조정안 승인·되돌리기→완료·도토리→목표 달성까지 확인. 실제 AI 모드·배포 서버는 `ENABLE_INTEGRATED_CHAT=true` 적용 후 확인 필요 |
| 이번 주 계획 레일 | 완료(실제 서버 확인) — 부하 박스(`GET /load`)·목표별 작업(`GET /tasks`)·원형 체크(`POST /tasks/{id}/progress`)·실행 취소(초안 API)·"○○ 끝냈어" 빠른 칩(#72). 이번 주 도토리 n/m은 보상 API 확정 후 |
| 목표 카드·로드맵 탭·작업/승인 카드 | 진행 중(Mock) — 작업 카드(`task_card`: 완료·미루기·시간 변경 요청·실행 취소)·보상 카드·조정안 카드(`replan_card`: 지금/승인 후 표·승인·거절·409 안내·되돌리기)·부하 박스 [조정안 보기]·로드맵 탭(`GET /goals/{id}/roadmap`: 단계 타임라인·진행 중 단계 작업 체크·[AI에게 이 단계 수정 요청]) 완료. (#82). 목표 탭: 학기 정보·목표 카드(완료 기준·기한·지금 단계)·제목·완료 기준 수정(`PATCH /goals/{id}`)·[+ 새 목표 추가]는 채팅으로 |
| 기억 패널·회고 화면·설정 | 부분 완료 — 주간 회고: 주 이동, 회고 만들기(`POST /reviews/weekly`), 5개 항목(요약·결과·사유·패턴·제안), [AI와 회고하기]. `narrative`는 B2가 저장하면 표시하고, 없으면 집계 수치만 문장으로 보여준다. 설정: 이번 주 가용 시간(저장·제안값 확정·마지막 변경 취소), 하루 기본 시간(`/availability-pattern`), 학기 수정(`PATCH /semesters/{id}`), 기억 관리(`/memories`: 켜기·끄기·확인·수정·삭제), 다람쥐 표시(브라우저에 저장). 회고·가용 시간·학기는 로컬 실제 서버로 확인, 기억은 서버에 데이터가 없어 Mock만 확인. 변경 이력(`GET /proposals`, #97): 답한 조정안을 최신순으로 보여주고 서버가 되돌릴 수 있다고 한 변경(`can_revert`)만 되돌리기, 로컬 실제 서버로 로컬 확인. 학기 리포트(`GET /reviews/semester`, 학기 고르기는 `GET /semesters`): 요약·결과·주별 완료 시간 그래프와 표·패턴, 서술은 API가 없어 수치만 문장으로 보여준다. 고정 일정은 API가 없어 미구현 |
| 다람쥐·도토리 UI | 진행 중 — 헤더 도토리 배지(`GET /rewards`)·학기·주 차 표시. 다람쥐 길을 채팅 머리줄로 옮김(방석에서 잠 → 채팅하면 길을 돌아다니고 15초 뒤 방석으로). (#82) 쓰다듬기(클릭·키보드)·말풍선, 끌어 옮기기(놓으면 길이나 방석에 내려앉음 — 채팅을 가리지 않는 원칙에 따라 화면 아무 곳에나 두지는 않음), 기록 완료·도토리 증가·조정안·목표·회고 반응, 설정에서 끄기 완료. 다람쥐 도구: 마우스를 올리면(터치·키보드는 누르면) 둘레에 메모장·계산기·달력·타임어택이 펼쳐지고, 끌어 옮길 수 있는 창으로 열린다. 달력은 학기·목표 기한·주별 작업(`GET /tasks`)을 함께 보여주고, 메모와 타이머는 서버 API가 없어 브라우저에만 저장(메모는 사용자별로 분리). 먹이주기(도토리 주기): 다람쥐 메뉴에서 도토리 1개를 준다. `POST /rewards/feed`(초안)를 Mock으로 구현했고 서버 API는 필요(B1) — 없으면 "준비 중"으로 안내 |
| 백엔드 연동 | 진행 중 — Supabase 이메일 로그인·회원가입, 모든 API에 인증 토큰, 401이면 로그인 화면으로. 실제 서버 응답 맞춤(`GET /rewards`), 응답 대기 안내, 빈 화면 [예시 데이터 채우기](`POST /dev/seed`). 레일·로드맵·실행 기록·도토리 실제 서버 확인 (#85). 채팅 카드(`ui_blocks`)·채팅 온보딩·지난 대화 불러오기 연동. 남은 것: B2 통합 채팅을 켠 배포 서버에서 확인 |

## 운영 전 반드시 처리할 것

- [x] 인증을 Supabase JWT 검증으로 구현하고, 인증 없는 접근 `401` 테스트 추가 (#14)
- [x] Alembic 마이그레이션 적용 (스키마 변경은 마이그레이션으로만) — `render.yaml` 시작 명령에서 `alembic upgrade head` (#66)
- [x] `ENABLE_DEV_ROUTES=false` — `render.yaml`에 고정, 배포 서버 `/dev/seed` 404 확인
- [ ] `CORS_ORIGINS`를 실제 프론트 도메인으로 제한 — Vercel 배포 후 Render 환경변수에 추가
- [x] Supabase 공개 테이블 RLS 활성화 (#77)
- [x] 다중 사용자 데이터 격리 테스트 — `tests/test_isolation.py`: ID 경로 31개 다른 사용자 `404` + 원본 불변, 목록·집계 격리 (#66)
- [ ] AI 요청 로그·사용자별 요청 한도·에러 모니터링
- [ ] DB 정기 백업 — 수동 백업 1회(2026-12-17, #89 마이그레이션 적용 전 `pg_dump`). 운영 데이터가 생기면 마이그레이션 적용 전 백업 → 별도 환경 확인 순서를 지킨다
- [ ] 개인정보·기억 삭제 처리 — 계정 탈퇴 시 삭제 범위·백업 보존 기간 결정 필요(open-decisions 11)
