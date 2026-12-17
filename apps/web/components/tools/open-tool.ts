import { toolInfo } from "@/components/tools/tools";
import { useToolsStore, type ToolId } from "@/stores/tools-store";

/** 도구 창을 연다. at(화면 좌표) 바로 아래에 두고, 없으면 화면 가운데 위쪽. 좁은 화면에서는 한 번에 하나만 */
export function openToolNear(id: ToolId, at?: { x: number; y: number }) {
  const { width, height } = toolInfo(id);
  const { windows, openTool } = useToolsStore.getState();
  // 여러 개를 열면 겹쳐 가리지 않게 조금씩 비켜 둔다
  const shift = windows.filter((w) => w.id !== id).length * 32;
  const x = (at?.x ?? window.innerWidth / 2) - width / 2 + shift;
  const y = (at?.y ?? 140) + 16 + shift;
  const fit = (v: number, size: number, max: number) => Math.max(8, Math.min(v, max - size - 8));
  openTool(
    { id, x: fit(x, width, window.innerWidth), y: fit(y, height, window.innerHeight) },
    window.matchMedia("(max-width: 859.98px)").matches,
  );
}
