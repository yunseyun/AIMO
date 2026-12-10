# CLAUDE.md

> 이 파일은 Claude Code가 **매 작업마다 가장 먼저 참조**하는 프로젝트 핵심 컨텍스트다.
> 세부 정책·설계·규칙은 `docs/` 하위 문서에 있으니, 작업 전 해당 문서를 반드시 확인한다.

---

## 1. 서비스 한 줄 요약

**AIMO(아이모)** — 대학생이 학기 목표를 말하면 AI가 목표·제약을 이해하고, 로드맵과 주간 작업을 만들고, 실행 기록과 일정 변화를 반영해 **계획을 실제로 조정**하며 학기 끝까지 함께하는 대화형 AI 에이전트. (Aim it. AIMO does the rest.)

핵심 루프: **대화 → 계획 → 실행 기록 → 재계획 → 기억 → 회고**.
스케줄러에 챗봇을 붙인 앱이 아니다. **대화가 실제 DB 상태를 바꾸고, 그 상태가 다음 대화에 반영**되어야 한다. 메인 화면은 채팅이며(다른 탭에서도 AI와 계속 대화 가능) 반응형 웹이다.

## 2. 기술 스택 요약

- **Frontend:** Next.js · React · TypeScript · Tailwind CSS · shadcn/ui · Zustand · TanStack Query
- **Backend:** Python 3.11+ · FastAPI · SQLAlchemy 2.x · Alembic · Pydantic v2
- **AI:** 학교 제공 BAZE API Gateway + OpenAI Python SDK (Responses API 직접 호출). 초기 연결 테스트 모델은 GPT-5.2이며, 기본 텍스트 응답을 검증하였다. Function Calling 및 Structured Outputs는 추후 검증한다. 멀티 에이전트·RAG·Vector DB는 쓰지 않는다. 복잡해지면 LangGraph 검토.
- **DB/Auth:** PostgreSQL + Supabase(인증). 로컬 개발 기본값은 SQLite.
- **배포:** Vercel(web) + Render(api) + Supabase(DB)
- **테스트:** pytest, Playwright
- 자세한 구성·환경변수·배포·운영 → **[docs/architecture.md](docs/architecture.md)**

## 3. 컨텍스트와 오너

| 컨텍스트 | 실제 위치 | 핵심 책임 | 오너 |
|---|---|---|---|
| **Auth / User** | `app/deps.py`, `services/user_service.py` | 로그인(Supabase JWT 검증), 학기 기간 설정 | 윤세윤 |
| **Goal / Roadmap** | `services/goal_service.py` | 목표 → 월별 결과물 → 작업 저장·조회 | 윤세윤 |
| **Planning** | `services/planning_service.py` | 고정 일정·가용 시간·부하 계산, 캘린더 데이터 | 윤세윤 |
| **Progress** | `services/progress_service.py` | 완료·부분 완료·미루기·건너뛰기 기록 | 윤세윤 |
| **Replan** | `services/proposal_service.py` | 조정안 pending → 승인 시 반영 + 변경 이력 | 윤세윤(적용) · 유현지(조정안 생성) |
| **Memory** | `services/memory_service.py` | 기억 저장·수정·삭제, 진술/추론 구분 | 윤세윤(데이터) · 유현지(활용) |
| **Review** | `services/review_service.py` | 주간·학기 리포트 근거 수치 계산 | 윤세윤(수치) · 유현지(서술) |
| **Reward** | `services/reward_service.py` | 도토리 지급(코드), 중복 방지 | 윤세윤 · 강대원(캐릭터 UI) |
| **Agent / Chat** | `apps/api/app/agents/` | 의도 해석, 대화 맥락, 도구 호출, 프롬프트 | 유현지 |
| **Web** | `apps/web/` | 채팅, 카드, 로드맵, 회고, 설정, 캐릭터 UI | 강대원 |
| **공통** | `app/config.py`, `db/` | 설정·DB 세션·마이그레이션 | 윤세윤 |

> 팀 3명: **F**(프론트) 강대원 · **B1**(서비스·데이터 백엔드) 윤세윤 · **B2**(AI 백엔드) 유현지. 파일 소유권·PR 규칙 → **[docs/team.md](docs/team.md)**

## 4. 구조 규칙

```
aimo/
├─ apps/
│  ├─ web/                 # Next.js (F)
│  └─ api/                 # FastAPI
│     ├─ app/
│     │  ├─ main.py · config.py · deps.py
│     │  ├─ routers/       # 얇은 HTTP 계층
│     │  ├─ services/      # 비즈니스 로직·트랜잭션 (B1). AI는 여기 함수만 호출
│     │  ├─ repositories/  # DB 조회·저장 (B1). 세션·user_id를 받아 사용
│     │  ├─ models/        # SQLAlchemy
│     │  ├─ schemas/       # Pydantic 입출력
│     │  ├─ db/
│     │  └─ agents/        # (B2) orchestrator, context_builder, prompts, tools
│     ├─ alembic/          # 마이그레이션
│     └─ tests/
├─ docs/
└─ CLAUDE.md
```

- **의존 방향:** `routers → services → repositories → models`. 라우터에 비즈니스 로직을 넣지 않는다.
- **B2(AI)는 DB를 직접 수정하지 않는다.** 반드시 `services/` 함수를 호출한다.
- 엔티티(SQLAlchemy 모델)를 응답으로 직접 노출하지 않고 `schemas/`로 변환한다.
- 전체 규칙 → **[docs/conventions.md](docs/conventions.md)**

## 5. 절대 어기지 않는 설계 원칙

1. **LLM은 제안, 코드가 실행.** DB 변경은 백엔드가 검증한 뒤에만. LLM의 자유 텍스트를 일정·수치의 진실로 취급하지 않는다.
2. **승인 없는 변경 금지.** 목표·마감·우선순위·일정 재배치는 영향 설명 → 사용자 승인 → 반영. 승인 안 된 건 "변경했어"라고 말하지 않는다.
3. **되돌릴 수 있게.** 승인된 모든 계획 변경은 `ChangeLog`에 남긴다. 변경과 이력은 한 트랜잭션.
4. **추론과 사실 분리.** 기억은 "사용자가 말한 선호"와 "기록에서 추론한 패턴"을 구분 저장하고, 사용자가 확인·수정·끄기·삭제할 수 있어야 한다.
5. **없는 수치를 만들지 않는다.** 리포트의 숫자는 코드가 계산한 기록 기반. 근거 없는 퍼센트·심리 진단 금지.
6. **UI는 데이터 계약으로.** AI는 UI 타입 + 구조화 데이터만 반환하고, 프론트는 미리 만든 컴포넌트를 렌더링한다. 카드는 `proposal_id` 등으로 서버가 검증한 데이터를 조회한다.
7. **보상은 코드가 지급.** LLM이 임의로 도토리를 지급하지 않는다. 같은 완료 이벤트에 중복 지급 금지.
8. **사용자 데이터 격리.** 모든 조회·수정은 인증된 `user_id` 기준, 다른 사용자 데이터는 404.
9. **Low pressure.** 미완료를 의지 부족으로 해석하지 않는다. 캐릭터는 압박·감시하지 않는다.
- 정책 상세(권한 표, 기억 운영, 회고 신뢰성) → **[docs/service-policy.md](docs/service-policy.md)**

## 6. 작업 시작 전 참조 문서

| 작업 성격 | 먼저 볼 문서 |
|---|---|
| 에이전트 정책·권한·기억·회고 규칙 확인 | [docs/service-policy.md](docs/service-policy.md) |
| **MVP 정책 결정 사항(가용 시간·진행 기록·승인·도토리 등)** | [docs/AIMO-S03-policy.md](docs/AIMO-S03-policy.md) |
| 엔티티·상태값·컨텍스트 경계 확인 | [docs/domain-design.md](docs/domain-design.md) |
| 테이블·필드·제약조건 상세 | [docs/data-model.md](docs/data-model.md) |
| 스택·환경변수·배포·운영 | [docs/architecture.md](docs/architecture.md) |
| 코딩 컨벤션·네이밍·에러 처리·테스트 | [docs/conventions.md](docs/conventions.md) |
| API 엔드포인트·요청/응답 형식·구현 상태 | [docs/api-spec.md](docs/api-spec.md) |
| **B2 도구가 호출할 B1 서비스 함수** | [docs/b1-service-functions.md](docs/b1-service-functions.md) |
| 개발 단계(Phase)·**구현 현황** | [docs/roadmap.md](docs/roadmap.md) |
| 캐릭터 포즈·`mascot` 상태 키 | [docs/character-guide.md](docs/character-guide.md) |
| 담당자·파일 소유권·협업 규칙 | [docs/team.md](docs/team.md) |
| **커밋 메시지·브랜치·PR·Issue/PR 템플릿** | [docs/git-workflow.md](docs/git-workflow.md) |
| **아직 결정 안 된 항목(임의 결정 금지)** | [docs/open-decisions.md](docs/open-decisions.md) |

## 7. 바이브코딩 작업 방식

- **한 번에 기능 하나.** 요청 하나 = PR 하나. 관련 없는 리팩터링을 섞지 않는다.
- 커밋 메시지는 `type: 기능 요약`, 브랜치는 `main`에서 딴 `type/이슈번호`, PR 제목은 `type: 기능 요약`이다 (`docs/git-workflow.md`). `main`에 직접 커밋하지 않는다.
- 코드를 쓰기 전에 **관련 docs를 읽고**, 바꿀 파일이 **내 소유 영역인지** 확인한다 (§3, `docs/team.md`).
- 코드를 쓴 뒤에는 **직접 실행해서 확인**한다: `pytest -q` 및 필요 시 `uvicorn`으로 API 호출. 실행하지 않고 "될 것"이라고 말하지 않는다.
- API 요청/응답 형식을 바꾸면 **`docs/api-spec.md`를 같은 PR에서 수정**한다. 프론트와 AI 담당자가 이 문서를 기준으로 Mock을 만든다.
- 스키마를 바꾸면 **Alembic 마이그레이션**을 만들고, 영향 범위(테스트, 시드, api-spec, domain-design)를 함께 고친다.
- 시크릿(`.env`, API 키)은 커밋하지 않는다. 새 환경변수는 `.env.example`에 키 이름만, `docs/architecture.md`에 설명을 추가한다.
- 모르는 요구사항을 추측해 구현하지 않고, **먼저 질문**한다 (§8).

자주 쓰는 명령어 (`apps/api` 생성 후, 해당 폴더에서):

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload        # http://localhost:8000/docs
pytest -q
curl -X POST localhost:8000/dev/seed # 개발·테스트용 고정 시나리오 데이터 (운영 비활성)
```

### 작업 완료 기준 (PR 전 체크)

- [ ] 로컬에서 정상 실행 · 정상 입력 시 기대 결과
- [ ] 잘못된 입력/API 오류 처리 (401·404·409·422)
- [ ] 최소 테스트 작성·실행
- [ ] API/데이터 형식 변경 시 문서 수정
- [ ] 충돌은 local에서 해결 후 작업 브랜치 push → PR 템플릿 작성 → **1명 이상 동의** 후 본인이 merge → 브랜치 삭제 → 병합 후에도 기본 기능 정상

## 8. 작업 시 주의

- **미결정 항목을 임의로 구현하지 않는다.** 습관 추론 기준, AI 모델·비용 한도, 시간표 입력 범위, 계정 탈퇴 시 데이터 보존 등은 [docs/open-decisions.md](docs/open-decisions.md)에서 "결정 필요" 상태다. 여유율 20%·주 기준·도토리 수치는 확정됐으니 그 문서의 값대로 구현한다. 건드릴 때는 먼저 확인하고, 결정이 없으면 사용자에게 묻는다.
- **문서-코드 정합성:** 문서는 목표 설계를 기준으로 쓰였다. 어떤 기능·API가 **실제로 구현돼 있는지**는 [docs/roadmap.md](docs/roadmap.md)의 구현 현황과 [docs/api-spec.md](docs/api-spec.md)의 상태 열, 그리고 코드로 확인한다. 구현 여부를 가정하지 않는다.
- 기능을 구현·완료하면 `docs/roadmap.md`의 구현 현황과 `docs/api-spec.md`의 상태를 같은 PR에서 갱신한다.
- 개발·테스트 전용 라우트(`/dev/*`)는 운영 환경에서 반드시 비활성화한다.
