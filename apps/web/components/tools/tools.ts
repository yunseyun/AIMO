import { Calculator, CalendarDays, NotebookPen, Timer, type LucideIcon } from "lucide-react";
import type { ToolId } from "@/stores/tools-store";

export interface ToolInfo {
  id: ToolId;
  label: string;
  icon: LucideIcon;
  /** 창 크기(px). 높이는 처음 여는 자리를 정할 때만 쓰는 어림값 */
  width: number;
  height: number;
}

/** 다람쥐 둘레에 펼쳐지는 순서 (왼쪽부터) */
export const TOOLS: ToolInfo[] = [
  { id: "memo", label: "메모장", icon: NotebookPen, width: 320, height: 350 },
  { id: "calculator", label: "계산기", icon: Calculator, width: 280, height: 400 },
  { id: "calendar", label: "달력", icon: CalendarDays, width: 320, height: 480 },
  { id: "timer", label: "타임어택", icon: Timer, width: 290, height: 400 },
];

export const toolInfo = (id: ToolId) => TOOLS.find((t) => t.id === id)!;
