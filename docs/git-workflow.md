# Git · 협업 규칙 (커밋 / 브랜치 / PR / 템플릿)

팀 공통 규칙이다. Claude Code도 커밋·브랜치·PR을 만들 때 이 문서를 따른다.

## 커밋 메시지

형식: `type: 기능 요약` (`:` 뒤에 한 칸 띄운다)

| type | 용도 |
|---|---|
| `feat` | 새로운 기능 구현 |
| `add` | feat 이외의 부수적인 코드 추가, 라이브러리 추가, 새로운 파일 생성 |
| `fix` | 코드 수정, 버그, 오류 해결 |
| `del` | 쓸모없는 코드 삭제 |
| `docs` | README나 WIKI 등 문서 개정 |
| `chore` | 내부 파일 수정 |
| `move` | 프로젝트 내 파일이나 코드의 이동 |
| `rename` | 파일 이름의 변경 |
| `merge` | 다른 브랜치를 merge하는 경우 |
| `style` | 코드가 아닌 스타일 변경 |
| `init` | Initial commit |
| `refactor` | 로직은 변경 없는 클린 코드를 위한 코드 수정 |

예) `feat: 목표 저장 API 구현`

## 브랜치

- **`main`**: 배포 기준 브랜치. **직접 커밋하지 않고**, 항상 동작하는 상태를 유지한다. (별도의 `dev` 브랜치는 두지 않는다)
- **작업 브랜치(`feat` 등)**: 각자 개발하는 브랜치. `main`에서 따고, **기능 단위로 생성**한다.
  - 할 일 **Issue를 먼저 등록**하고, 그 이슈 번호로 브랜치를 만든 뒤 작업한다.
- **네이밍:** `type/이슈번호`
  - 기능 개발 `feat` · 리팩토링 `refactor` · 수정 `fix`
  - 예) `feat/1`
- PR은 `main`으로 보낸다. `main`에 merge되면 곧 배포 대상이 되므로, merge 전에 로컬 실행과 테스트를 확인한다.

## PR

- **PR 제목:** `type: 기능 요약` (예: `feat: 목표 저장 API 구현`)
- 브랜치 작업이 끝나면 PR을 보낸다. **PR은 되도록 하나의 기능만** 담는다.
  - 예외: 저장소에 기본 코드를 처음 올리는 PR(#1)은 여러 기능이 한 번에 들어간다.
- **항상 local에서 충돌을 해결한 뒤** remote에 올린다.
- PR을 올린 뒤 **팀 카톡방에 PR 링크를 공유**한다.
- **1명 이상의 동의**를 받으면 merge한다. 리뷰를 반영한 뒤 **본인이 merge**한다.
- merge 메시지: `Merge {브랜치이름}/{이슈번호}` (예: `Merge feat/1`)
- 작업을 마친 뒤 **해당 브랜치를 삭제**한다.

## 템플릿

실제 파일 위치:
- Issue 템플릿: `.github/ISSUE_TEMPLATE/issue_template.md`
- PR 템플릿: `.github/pull_request_template.md`

### Issue

```markdown
## 📱 Description
<!-- 진행할 작업을 설명해주세요 -->

## 📱 To-do
<!-- 작업을 수행하기 위해 해야할 태스크를 작성해주세요 -->
- [ ] todo1

## 📱 ETC
<!-- 특이사항 및 예정 개발 일정을 작성해주세요 -->
```

### PR

```markdown
## 📒 Issue Number
<!-- 작업한 이슈 번호를 명시해주세요 -->
closed #[issue-number]

## 📒 Description
<!-- 작업 내용에 대한 설명을 적어주세요 -->

## 📒 Test Result
<!-- local에서 테스트한 결과를 첨부합니다 (Postman/Swagger 요청 결과, pytest 출력, 화면 캡처 등) -->

## 📒 To Reviewer
<!-- 리뷰 받고 싶은 포인트를 작성합니다 -->
```

## 프로젝트 문서와의 연결

- PR 전 체크리스트(실행·테스트·문서 수정 등)는 `CLAUDE.md` §7을 따른다.
- API/데이터 형식이 바뀌면 같은 PR에서 `docs/api-spec.md` 등 관련 문서를 수정한다.
- 시크릿(`.env`, API 키)은 커밋하지 않는다.
