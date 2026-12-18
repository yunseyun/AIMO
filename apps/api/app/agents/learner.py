"""P0: 명시된 계획 선호만 구조화한다. 과거 대화 재처리나 자동 습관 추론은 하지 않는다."""
from dataclasses import dataclass
import re
from typing import Literal


@dataclass(frozen=True)
class Preference:
    kind: Literal['duration', 'time', 'keep']
    topic: str | None
    value: int | str

    @property
    def scope(self) -> str | None:
        return f'{self.topic} 작업' if self.topic else None

    @property
    def content(self) -> str:
        target = self.topic or '작업'
        if self.kind == 'duration':
            return f'{target}은 {self.value}분 단위로 나눠서 추천해 줘'
        if self.kind == 'keep':
            return f'{target} 작업은 재계획할 때 우선 유지해 줘'
        return f'{target}은 {self.value}에 집중이 잘돼'


@dataclass(frozen=True)
class MemoryIntent:
    action: Literal['suggest', 'save', 'list', 'update', 'off', 'on', 'delete', 'confirm', 'forget', 'clarify', 'patterns', 'suggest_small']
    preference: Preference | None = None
    memory_id: int | None = None


# 한정된 학습/작업 주제만 지원. 자유 텍스트, 사적 정보, 복합 업무 지시를 저장하지 않는다.
_TOPICS = r'코딩|프로그래밍|공부|영어|논문|자료 조사|발표|프로젝트|독서|과제|복습|작업'
_REQUEST = r'(?:줘|주세요|줘요)'


def parse_preference(text: str) -> Preference | None:
    text = ' '.join(text.strip().rstrip('.!。！ ').split())
    duration = re.fullmatch(rf'(?:앞으로\s+)?(?:(?P<topic>{_TOPICS})(?:\s*작업)?(?:은|는|을|를)?\s+)?(?P<n>\d{{1,3}})\s*분\s*(?:씩|단위로)\s*(?:나눠서|나눠|나누어)\s*(?:추천해\s*)?{_REQUEST}', text)
    if duration:
        n = int(duration['n'])
        topic = duration['topic']
        return Preference('duration', topic if topic != '작업' else None, n) if 5 <= n <= 180 else None
    keep = re.fullmatch(rf'(?P<topic>{_TOPICS})\s*작업(?:은|는|을|를)?\s*(?:재계획할\s*때\s*)?우선\s*유지해\s*{_REQUEST}', text)
    if keep and keep['topic'] != '작업':
        return Preference('keep', keep['topic'], 'keep')
    time = re.fullmatch(rf'(?:나는|난|저는|저는요)?\s*(?:(?P<topic>{_TOPICS})(?:은|는|할\s*때)?\s+)?(?P<time>아침|오전|오후|저녁|밤)에\s*(?:(?P<after>{_TOPICS})(?:이|가)?\s+)?(?:더\s*)?(?:집중이\s*잘\s*돼|잘\s*돼)(?:요)?', text)
    if time and not (time['topic'] and time['after']):
        topic = time['topic'] or time['after']
        return Preference('time', topic if topic != '작업' else None, time['time'])
    return None


def parse_memory_turn(message: str) -> MemoryIntent | None:
    raw = message.strip()
    if re.match(r'^(?:목표|완료\s*기준|기한|학기\s*이름|이름|시작일|종료일)\s*[:：]', raw):
        return None
    text = raw.rstrip('.!。！ ')
    if text in ('내 기억 보여줘', '기억 목록', '기억 보여줘', 'AI가 알게 된 나', '내 선호 알려줘'):
        return MemoryIntent('list')
    if text in ('내가 어떤 패턴이 있어?', '내가 어떤 패턴이 있어', '내 습관 알려줘'):
        return MemoryIntent('patterns')
    if text in ('이건 기억하지 마', '이거 기억하지 마', '기억하지 마', '기억 안 할래'):
        return MemoryIntent('forget')
    if re.search(r'[?？;；\n\r"“”‘’]', text):
        return MemoryIntent('clarify') if re.match(r'^기억\s*(?:#|해|저장)', text) else None
    match = re.fullmatch(r'기억\s*#\s*([1-9][0-9]{0,17})\s*(삭제|꺼줘|꺼 줘|켜줘|켜 줘|확인|수정\s*[:：]\s*(.+))', text)
    if match:
        op = match[2]
        if op.startswith('수정'):
            pref = parse_preference(match[3])
            return MemoryIntent('update', pref, int(match[1])) if pref else MemoryIntent('clarify')
        return MemoryIntent({'삭제':'delete', '꺼줘':'off', '켜줘':'on', '확인':'confirm'}[op.replace(' ', '')], memory_id=int(match[1]))
    save = re.fullmatch(r'기억(?:해\s*(?:줘)?|\s*저장)\s*[:：]\s*(.+)', text)
    if save:
        pref = parse_preference(save[1])
        return MemoryIntent('save', pref) if pref else MemoryIntent('clarify')
    if re.fullmatch(rf'긴\s+(?:{_TOPICS})\s*작업(?:은|이|을)?\s*(?:한 번에\s*)?(?:시작하기|하기)\s*부담스러워(?:요)?', text):
        return MemoryIntent('suggest_small')
    pref = parse_preference(text)
    if pref:
        # 명시적인 지속적 추천 요청은 저장 의사가 명확하다. 집중 시간 진술은 별도 동의.
        return MemoryIntent('suggest' if pref.kind == 'time' else 'save', pref)
    if re.match(r'^기억\s*(?:#|해|저장)', text) or re.fullmatch(r'(?:난|나는|저는)\s*(?:아침형|저녁형|밤형)(?:이|가)?\s*아니야(?:요)?', text):
        return MemoryIntent('clarify')
    return None


def usable_preferences(memories) -> list[str]:
    """허용된 구조만 LLM에 전달. off/미확인 추론 및 미지원 자유 텍스트는 제외."""
    by_key = {}
    # 명시적 선호 우선; 같은 종류/범위에선 최신 행 우선.
    for m in sorted(memories, key=lambda m: (m.kind == 'stated', m.id)):
        if m.status != 'active' or (m.kind != 'stated' and not m.last_confirmed_at):
            continue
        pref = parse_preference(m.content)
        if pref and (m.scope is None or m.scope == pref.scope):
            by_key[(pref.kind, pref.topic)] = pref.content
    return list(by_key.values())[-30:]


def duration_for(preferences: list[str], goal: str) -> int | None:
    prefs = [p for text in preferences if (p := parse_preference(text)) and p.kind == 'duration']
    scoped = [p for p in prefs if p.topic and p.topic in goal]
    global_ = [p for p in prefs if p.topic is None]
    choices = scoped or global_
    return int(choices[-1].value) if choices else None


def keep_preferred(preferences, *titles: str) -> bool:
    return any(p.kind == 'keep' and p.topic and any(p.topic in title for title in titles)
               for text in preferences if (p := parse_preference(text)))


def without_memory_turns(messages):
    """기억 전용 턴은 일반 대화 LLM의 과거 문맥에서 제외한다 (원본 대화는 보존)."""
    result = []
    for i, msg in enumerate(messages):
        if msg.role == 'assistant' and any(b.get('type') == 'memory_panel' for b in msg.ui_blocks):
            continue
        if msg.role == 'user':
            next_msg = messages[i + 1] if i + 1 < len(messages) else None
            if parse_memory_turn(msg.content) is not None or (next_msg and next_msg.role == 'assistant'
                    and any(b.get('type') == 'memory_panel' for b in next_msg.ui_blocks)):
                continue
        result.append(msg)
    return result


def qualitative_pattern(events) -> str:
    """현재 유효한 최신 이벤트만 사용. 단일 작업 반복 기록을 여러 표본으로 세지 않는다."""
    latest = {}
    for event in events:
        old = latest.get(event.task_id)
        if old is None or old.id < event.id:
            latest[event.task_id] = event
    samples = [e for e in latest.values() if e.kind != 'undo']
    delayed = [e for e in samples if e.note in ('생각보다 오래 걸렸어', '생각보다 오래 걸렸어요',
                 '예상보다 오래 걸렸어', '예상보다 오래 걸렸어요', '생각보다 시간이 많이 걸렸어',
                 '예상보다 시간이 많이 걸렸어', '생각보다 시간이 많이 걸렸어요', '예상보다 시간이 많이 걸렸어요')]
    if len(samples) < 3 or len(delayed) < 2:
        return f'최근 28일 활성 목표의 작업별 최신 기록 {len(samples)}개를 확인했어요. 반복 경향으로 제안할 근거는 아직 충분하지 않아요.'
    evidence = ', '.join(f'작업 #{e.task_id}/기록 #{e.id}' for e in delayed[:10])
    return (f'최근 28일 활성 목표의 작업별 최신 기록 {len(samples)}개 중 {len(delayed)}개에 예상보다 오래 걸렸다는 직접 피드백이 있어요. '
            f'근거: {evidence}. 일부 작업에서 시간 부담이 있었을 가능성이 있지만 습관이나 능력으로 단정하지 않아요. '
            '실제 소요 시간 배율은 계산하지 않았고, 새 기억이나 계획도 저장하지 않았어요. 원하는 작업 단위를 직접 알려주면 다음 추천에 참고할게요.')
