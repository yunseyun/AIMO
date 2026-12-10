export type PanelView = "goals" | "roadmap" | "review" | "settings";
export type AppView = "chat" | PanelView;

export interface AppTab {
  view: AppView;
  href: `/${AppView}`;
  label: string;
}

/** 상단 세그먼트 탭 5칸 (AIMO_frontend_guide.md §2.1). 채팅 = home 모드 */
export const APP_TABS: readonly AppTab[] = [
  { view: "chat", href: "/chat", label: "채팅" },
  { view: "goals", href: "/goals", label: "목표" },
  { view: "roadmap", href: "/roadmap", label: "로드맵" },
  { view: "review", href: "/review", label: "회고" },
  { view: "settings", href: "/settings", label: "설정" },
];

export function viewFromPathname(pathname: string): AppView {
  const segment = pathname.split("/")[1];
  const tab = APP_TABS.find((t) => t.view === segment);
  return tab?.view ?? "chat";
}

export function tabLabel(view: AppView): string {
  return APP_TABS.find((t) => t.view === view)?.label ?? "";
}

/** 받침에 맞춰 목적격 조사를 붙인다. 예: 목표를, 로드맵을 */
export function withObjectParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1) - 0xac00;
  if (code < 0 || code > 11171) return `${word}를`;
  return `${word}${code % 28 === 0 ? "를" : "을"}`;
}
