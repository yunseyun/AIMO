import { create } from "zustand";

/**
 * 화면 상태만 둔다. 서버 데이터(목표·작업·부하·조정안·기억)는 TanStack Query로 가져온다.
 * 어떤 탭이 열려 있는지(home/panel)는 URL에서 읽는다.
 * 설정 저장 위치(로컬/서버)가 정해지기 전이라 persist는 하지 않는다.
 */
interface UiState {
  railOpen: boolean;
  setRailOpen: (open: boolean) => void;
}

export const useUiStore = create<UiState>()((set) => ({
  railOpen: true,
  setRailOpen: (railOpen) => set({ railOpen }),
}));
