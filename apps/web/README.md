# AIMO Web (`apps/web`)

AIMO 프론트엔드. Next.js 16 (App Router) · React 19 · TypeScript · Tailwind CSS 4 · Zustand · TanStack Query.

## 실행

```bash
cd apps/web
npm install
npm run dev     # http://localhost:3000 (→ /chat)
npm run lint
npm run build
```

> ⚠️ 개발 서버는 **http://localhost:3000** 으로 연다. `192.168.x.x` 같은 네트워크 주소로 열면 Next.js가 개발용 스크립트를 막아서
> 화면은 보이지만 버튼(채팅 전송·칩 등)이 동작하지 않는다. 다른 기기에서 열어야 하면 `next.config.ts`의 `allowedDevOrigins`에 그 주소를 추가한다.

Next.js 16은 이전 버전과 API가 다르다. 코드를 쓰기 전에 `node_modules/next/dist/docs/`의 해당 문서를 확인한다(`AGENTS.md`).

## 구조

| 경로 | 내용 |
| --- | --- |
| `app/(app)/layout.tsx` | 공통 틀(AppShell). 채팅은 탭이 바뀌어도 유지된다 |
| `app/(app)/{chat,goals,roadmap,review,settings}/page.tsx` | 탭별 화면. `/chat`이 home, 나머지는 패널로 열린다 |
| `components/layout/` | 헤더, 세그먼트 탭, AppShell(home/panel 전환) |
| `components/chat/` | ChatPanel |
| `components/rail/` | 이번 주 계획 레일 |
| `components/character/` | 다람쥐 펫(길, 이후 SquirrelWidget) |
| `components/common/` | 공통 UI (빈 상태, 아이콘) |
| `lib/` | 유틸(`cn`), 탭 정의 |
| `stores/` | Zustand UI 상태 (서버 데이터는 넣지 않는다) |
| `public/aimo/` | 로고(`brand/`), 다람쥐 포즈 32종(`pet/`) |

## 디자인 토큰

`app/globals.css`의 `@theme`에 정의한다. Tailwind 기본 색은 비활성화했고 가이드 색만 쓸 수 있다.

- 색: `milk` `cream` `lav-soft` `lav` `violet` `violet-deep` `ink` `muted` `faint` `acorn` `acorn-deep` `blush` `card` `line` `line-strong` `ok-bg/ink` `pink-bg/ink`
- 모서리: `rounded-sm`(12) `rounded-md`(16) `rounded-lg`(24) `rounded-full`
- 이징: `ease-aimo`, 데스크톱 경계: `desk:`(860px 이상)
- 숫자 정렬: `tabular`
- `prefers-reduced-motion`이면 모든 애니메이션을 끈다.

## 규칙

- 서버 데이터는 TanStack Query, 화면 상태만 Zustand.
- AI가 준 UI 블록은 미리 만든 컴포넌트로만 렌더링한다. 카드 데이터는 `ref` ID로 서버에서 조회한다.
- API가 준비되기 전에는 `docs/api-spec.md` 예시 형식의 Mock으로 만든다.
- 기능마다 로딩·빈 상태·에러 UI를 함께 만든다. 모바일 화면을 먼저 확인한다.
