import { create } from "zustand";
import { persist } from "zustand/middleware";

/**
 * 화면 상태만 둔다. 서버 데이터(목표·작업·부하·조정안·기억)는 TanStack Query로 가져온다.
 * 어떤 탭이 열려 있는지(home/panel)는 URL에서 읽는다.
 * 캐릭터 표시 여부만 이 브라우저(localStorage)에 남긴다. 서버에는 저장할 곳이 없다.
 */
interface UiState {
  railOpen: boolean;
  setRailOpen: (open: boolean) => void;
  /** 다람쥐 표시 (설정에서 끌 수 있다) */
  showPet: boolean;
  setShowPet: (show: boolean) => void;
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      railOpen: true,
      setRailOpen: (railOpen) => set({ railOpen }),
      showPet: true,
      setShowPet: (showPet) => set({ showPet }),
    }),
    { name: "aimo-ui", partialize: ({ showPet }) => ({ showPet }) },
  ),
);
