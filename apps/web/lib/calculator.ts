/*
 * 계산기 계산. eval을 쓰지 않고 식을 직접 읽는다. 곱하기·나누기를 더하기·빼기보다 먼저 계산한다.
 */

export interface CalcState {
  expr: string;
  /** = 을 누른 뒤. 다음 숫자는 새 식으로 시작하고, 연산자는 결과에 이어 붙인다 */
  done: boolean;
  /** 방금 계산한 식 (결과 위에 작게 보여준다) */
  history: string;
  error: string | null;
}

export const CALC_EMPTY: CalcState = { expr: "", done: false, history: "", error: null };

const MAX_LENGTH = 40;
const MAX_DIGITS = 12;
const isOp = (ch: string | undefined) => ch !== undefined && "+-*/".includes(ch);

/** 식의 값. 식이 잘못됐으면 null, 0으로 나누면 Infinity 또는 NaN */
export function evaluate(expr: string): number | null {
  const tokens = expr.match(/\d+(?:\.\d*)?(?:e[+-]?\d+)?%?|[+\-*/]/g);
  if (!tokens || tokens.join("") !== expr) return null;
  if (isOp(tokens.at(-1))) tokens.pop();
  // 맨 앞의 마이너스는 음수 부호
  let sign = 1;
  if (tokens[0] === "-") {
    sign = -1;
    tokens.shift();
  }
  if (tokens.length % 2 === 0) return null;
  const value = (t: string) => (t.endsWith("%") ? Number(t.slice(0, -1)) / 100 : Number(t));

  let sum = 0;
  let term = sign * value(tokens[0]);
  for (let i = 1; i < tokens.length; i += 2) {
    const next = value(tokens[i + 1]);
    if (tokens[i] === "*") term *= next;
    else if (tokens[i] === "/") term /= next;
    else {
      sum += term;
      term = tokens[i] === "-" ? -next : next;
    }
  }
  // 0.1 + 0.2 = 0.30000000000000004 같은 소수 오차를 없앤다
  const result = Number((sum + term).toPrecision(12));
  return Object.is(result, -0) ? 0 : result;
}

/** 키: 0-9 . + - * / % = C(모두 지우기) B(한 글자 지우기) */
export function pressKey(state: CalcState, key: string): CalcState {
  const s: CalcState = state.error ? CALC_EMPTY : state;
  const last = s.expr.at(-1);
  const append = (text: string, expr = s.expr): CalcState =>
    expr.length + text.length > MAX_LENGTH ? s : { expr: expr + text, done: false, history: "", error: null };

  if (key === "C") return CALC_EMPTY;
  if (key === "B") return s.done ? CALC_EMPTY : { ...s, expr: s.expr.slice(0, -1) };

  if (key === "=") {
    if (!s.expr || s.done) return s;
    const value = evaluate(s.expr);
    if (value === null) return { ...s, error: "계산할 수 없어요" };
    if (!Number.isFinite(value)) return { ...s, error: "0으로 나눌 수 없어요" };
    return { expr: String(value), done: true, history: s.expr, error: null };
  }

  if (isOp(key)) {
    if (!s.expr) return key === "-" ? append("-") : s;
    if (s.expr === "-") return s;
    return isOp(last) ? append(key, s.expr.slice(0, -1)) : append(key);
  }

  if (key === "%") return last !== undefined && /\d/.test(last) ? append("%") : s;

  // 숫자와 소수점
  const expr = s.done ? "" : s.expr;
  if (expr.endsWith("%")) return s;
  const current = expr.match(/[\d.]*$/)![0];
  if (key === ".") return current.includes(".") ? s : append(current ? "." : "0.", expr);
  if (current === "0") return append(key, expr.slice(0, -1));
  if (current.replace(".", "").length >= MAX_DIGITS) return s;
  return append(key, expr);
}

/** 화면 표시: 천 단위 쉼표, × ÷ − 기호 */
export function displayExpr(expr: string): string {
  return expr
    .replace(/\d+(?:\.\d*)?(?:e[+-]?\d+)?/g, (n) => (n.includes("e") ? n : n.replace(/^\d+/, (i) => i.replace(/\B(?=(\d{3})+$)/g, ","))))
    .replace(/(?<!e)([+\-*/])/g, (op, _ch, at: number) => {
      const sign = { "+": "+", "-": "−", "*": "×", "/": "÷" }[op as "+" | "-" | "*" | "/"];
      return at === 0 ? sign : ` ${sign} `;
    });
}
