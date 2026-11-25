# AIMO

AIMO(아이모)는 대학생의 학기 목표를 월별 결과물과 주간 작업으로 나누는 대화형 AI 에이전트입니다. 학생이 대화로 실행 기록이나 일정 변화를 알려주면, 아이모가 계획 조정안을 제안하고 학생이 승인한 변경을 반영하는 서비스를 목표로 합니다.

## 폴더 구조

| 경로 | 용도 |
| --- | --- |
| `apps/web/` | Next.js 프론트엔드 작업 공간 |
| `apps/api/` | FastAPI 백엔드 작업 공간과 환경변수 예시 |
| `docs/` | 아키텍처, API 명세, 역할 분담, 협업 규칙 |
| `.github/` | 이슈 및 PR 작성 템플릿 |

## 클론 후 개발 준비

저장소 루트에서 API 환경변수 예시를 복사합니다.

```powershell
Copy-Item apps/api/.env.example apps/api/.env
```

macOS와 Linux에서는 `cp apps/api/.env.example apps/api/.env`를 사용합니다. 기본 DB 주소는 로컬 SQLite를 가리킵니다. Supabase와 OpenAI 항목은 해당 연동을 시작할 때 개인 `.env`에 입력합니다.

S-02 단계에서는 여기까지 준비하면 됩니다. 의존성 설치와 앱 실행은 각 앱의 초기화 작업에서 안내합니다. 작업을 시작할 때는 [Git 협업 규칙](docs/git-workflow.md)에 따라 이슈 번호로 브랜치를 만듭니다. [아키텍처와 환경변수](docs/architecture.md) · [팀 역할](docs/team.md)
