"""Explicit goal achievement and semester review intents; never infer a write."""
import re


def goal_completion_target(message: str) -> str | None:
    text = message.strip()
    if any(c in text for c in '?？\n\r;"“”'):
        return None
    text = text.rstrip('.!。！ ')
    suffix = r'(?:달성했어(?:요)?|달성했습니다|완료했어(?:요)?|완료했습니다|끝냈어(?:요)?)'
    if re.fullmatch(r"(?:이 |그 )?목표(?:를|을)?\s+" + suffix, text):
        return ""
    match = re.fullmatch(r'목표\s+(.+?)\s+' + suffix, text) or re.fullmatch(
        r'(.+?)\s+목표(?:를|을)?\s+' + suffix, text)
    if not match:
        return None
    target = ' '.join(match[1].split())
    if not target or re.search(r'(?:^|\s)(?:아직|안|못|만약|혹시)(?:\s|$)|그리고|하지만|라고|말고|다면', target):
        return None
    return target


def is_semester_review(message: str) -> bool:
    text = ' '.join(message.strip().rstrip('.!?。！？ ').split())
    return bool(re.fullmatch(r'(?:현재 |기존 )?학기 정보(?:를)?\s*(?:확인|수정|변경|다시 확인)(?:해\s*줘(?:요)?|해\s*주세요|하고\s*싶어(?:요)?)?', text))
