# AIMO API (B1: 서비스·데이터 백엔드)

## 로컬 실행

```bash
cd apps/api
python -m venv .venv && source .venv/bin/activate   # 윈도우: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

- http://localhost:8000/health → `{"status":"ok"}`
- http://localhost:8000/docs → Swagger (프론트/AI 담당자에게 이 주소를 공유)
- `POST /dev/seed` → 개발·테스트용 고정 시나리오 데이터로 초기화 (**운영에서는 `ENABLE_DEV_ROUTES=false`**)
- `POST /dev/reset` → 데모 유저만 남기고 초기화 (목표 설정부터 시연)
- http://localhost:8000/demo/ → 시연 화면. 목표 저장 → 로드맵 → 실행 기록 → 재계획 승인을 실제 API로 보여준다

## 테스트

```bash
pytest -q
```

## 배포 (Render 기준)

- Root Directory: `apps/api`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health Check Path: `/health`
- 환경변수: `DATABASE_URL`(Supabase Postgres), `CORS_ORIGINS`(Vercel 도메인)
- Supabase Postgres 연결 오류 시 Supabase의 **Connection pooling(Session pooler)** 주소를 사용해 보세요.
  (Render 무료 플랜은 IPv6 직접 연결이 막힌 경우가 있음)

## 구조

- `routers/` 얇은 HTTP 계층 → `services/` 비즈니스 로직 → `models/` DB
- **B2(AI)는 DB를 직접 건드리지 않고 `services/` 함수만 호출** (예: `goal_service.create_goal`, `progress_service.record_progress`, `proposal_service.create_proposal`)
- 인증: 현재 `app/deps.py`의 `get_current_user_id`가 임시 고정 유저를 반환한다. Supabase JWT 검증으로 이 함수만 교체하면 된다.
- 테이블: 현재 시작 시 `create_all`로 생성한다. 운영 전 Alembic 마이그레이션으로 전환한다.
- 구현 현황과 남은 작업은 `docs/roadmap.md`, API 계약은 `docs/api-spec.md` 참조
