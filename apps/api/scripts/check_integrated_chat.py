"""Isolated API smoke check. Never points the app at the configured application DB."""
import argparse
import json
import asyncio
from contextlib import ExitStack
from datetime import timedelta
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Lock
import time
from unittest.mock import patch
from uuid import uuid4

API_ROOT = Path(__file__).resolve().parents[1]


class CheckFailed(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise CheckFailed(message)


def isolated_env(db_path, mode, secret):
    """Environment values take precedence over .env, including its DB/auth settings."""
    values = {
        'DATABASE_URL': 'sqlite:///' + db_path.resolve().as_posix(),
        'AI_MODE': mode,
        'ENABLE_INTEGRATED_CHAT': 'true',
        'ENABLE_DEV_ROUTES': 'false',
        'SUPABASE_URL': 'https://smoke.invalid',
        'SUPABASE_JWT_SECRET': secret,
        'PLANNING_BUFFER_PERCENT': '20',
    }
    if mode == 'mock':
        values.update(OPENAI_API_KEY='', OPENAI_BASE_URL='', OPENAI_MODEL='')
    return values


class CallBudget:
    """Each current LLM adapter creates one client per request; no SDK retries."""
    def __init__(self, limit, factory, error_type):
        self.limit, self.factory, self.error_type = limit, factory, error_type
        self.used = 0
        self.denied = 0
        self.lock = Lock()

    def __call__(self):
        with self.lock:
            if self.used >= self.limit:
                self.denied += 1
                raise self.error_type('Smoke check LLM call budget exhausted.')
            self.used += 1
        return self.factory()


def card(response, kind):
    for block in response.get('ui_blocks', []):
        if block['type'] == kind:
            return block['ref']
    raise CheckFailed(f'{kind} 미반환. 직전 AI 응답을 확인하세요.')


async def journey(app, settings, *, qa=False, quiet=False, marks=None, turns=None):
    def mark(label):
        if marks is not None:
            marks.append(label)
        print(f"[PASS] {label}")
    import httpx
    import jwt
    from app.utils.time import today_kst

    today = today_kst()
    monday = today - timedelta(days=today.weekday())
    end = today + timedelta(days=55)
    def auth(user=None):
        now = int(time.time())
        return {'Authorization': 'Bearer ' + jwt.encode({
            'sub': user or str(uuid4()), 'aud': 'authenticated',
            'iss': settings.supabase_url + '/auth/v1', 'iat': now, 'exp': now + 3600,
        }, settings.supabase_jwt_secret, algorithm='HS256')}
    synthetic_user = str(uuid4())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://smoke.invalid', headers=auth(synthetic_user)) as api:
        async def request(method, path, *, expected=200, **kwargs):
            r = await api.request(method, path, **kwargs)
            # No auth headers, URLs of external providers, or raw exception traces are printed.
            require(r.status_code == expected, f'{method} {path}: HTTP {r.status_code}, expected {expected}')
            return r.json()

        require((await request('GET', '/health'))['status'] == 'ok', 'health failed')
        await request('GET', '/semesters/current', expected=404)
        body = {'request_id': str(uuid4())}
        start = await request('POST', '/chat/start', json=body)
        require(start['assistant_message'] is not None, '학기 시작 질문 누락')
        require(await request('POST', '/chat/start', json=body) == start, '시작 요청 중복 처리 실패')
        mark('최초 질문 / 중복 시작 요청')
        cid = start['conversation_id']

        async def send(text, action=None):
            body = {'conversation_id': cid, 'message': text}
            if action is not None:
                body['action'] = action
            started = time.perf_counter()
            try:
                response = await request('POST', '/chat', json=body)
            finally:
                if turns is not None:
                    turns.append(round(time.perf_counter()-started, 4))
            if not quiet:
                print('사용자:', text, '\nAI:', response['content'])
            return response

        async def confirm(kind, draft):
            return await send('카드 확정', {'type': f'confirm_{kind}_draft', 'draft_id': draft})

        async def status(draft, *, headers=None, expected=200):
            kw = {'headers': headers} if headers else {}
            return await request('GET', f'/conversations/{cid}/drafts/{draft}', expected=expected, **kw)

        for text in ('학기 이름: 테스트 학기', f'시작일: {today}', f'종료일: {end}'):
            response = await send(text)
        semester = card(response, 'semester_card')
        sd = semester['draft_id']
        require(semester['status'] == 'pending' and semester['name'] == '테스트 학기' and semester['start_date'] == str(today) and semester['end_date'] == str(end), '학기 초안 불일치')
        await request('GET', '/semesters/current', expected=404)
        await status(sd, headers=auth(), expected=404)
        saved = await confirm('semester', sd)
        sid = card(saved, 'semester_card')['semester_id']
        require((await status(sd))['result'] == {'semester_id': sid}, '학기 확정 원장 불일치')
        require(await confirm('semester', sd) == saved, '학기 확정 재시도 불일치')
        mark('학기 초안 / 승인 / 타인 접근 차단')

        for week in (monday, monday + timedelta(days=7)):
            await send(f'{week} 가용 시간: 480분')
            load = await request('GET', '/load', params={'week_start': str(week)})
            require(load['available_minutes'] == 480 and load['availability_confirmed'], '가용 시간 저장 실패')
        for text in ('목표: 파이썬 연습 프로젝트 완성', '완료 기준: 실행 가능한 작은 프로그램 1개 완성', '기한: 미정'):
            response = await send(text)
            if any(b['type'] == 'goal_card' for b in response['ui_blocks']):
                break
        if not any(b['type'] == 'goal_card' for b in response['ui_blocks']):
            response = await send('계획 다시 생성')
        draft = card(response, 'goal_card')
        require(draft['status'] == 'pending' and draft['confirmable'], '목표 초안 확정 불가: ' + str(draft.get('confirmation_requirements')))
        require(len(draft['goals']) == 1 and draft['goals'][0]['milestones'], '단일 목표 및 마일스톤 필요')
        require(draft['goals'][0]['completion_criteria'] and draft['goals'][0]['deadline'] is None, '완료 기준 또는 미정 기한 불일치')
        require(await request('GET', '/goals') == [], '승인 이전 목표 저장됨')
        gd = draft['draft_id']
        saved = await confirm('goal', gd)
        gid = card(saved, 'goal_card')['goal_ids'][0]
        require((await status(gd))['result'] == {'goal_ids': [gid]}, '목표 확정 원장 불일치')
        require(await confirm('goal', gd) == saved, '목표 확정 재시도 불일치')
        require((await request('GET', f'/goals/{gid}'))['semester_id'] == sid, '목표 학기 연결 실패')
        mark('Coach / Planner / 목표 원장 / 승인')

        tasks = await request('GET', '/tasks', params={'week_start': str(monday)})
        eligible = [t for t in tasks if t['status'] == 'todo' and t['est_minutes'] > 0]
        require(eligible, '이번 주 미착수 작업이 없어 재계획 검증 불가')
        tid = eligible[0]['id']
        before = await request('GET', f'/tasks/{tid}')
        queried = await send('이번 주 할 일 알려줘')
        require(any(b['type'] == 'task_card' and b['ref']['task_id'] == tid for b in queried['ui_blocks']), '작업 카드 조회 실패')
        proposal = card(await send('이번 주 가용 시간: 0분'), 'replan_card')['proposal_id']
        require(await request('GET', f'/tasks/{tid}') == before, '승인 전에 작업 변경됨')
        await request('POST', f'/proposals/{proposal}/reject')
        load = await request('GET', '/load', params={'week_start': str(monday)})
        require(load['available_minutes'] == 0 and load['remaining_minutes'] > 0, '거절 시 가용 시간 보존 실패')
        require(await request('GET', f'/tasks/{tid}') == before, '거절 후 작업 변경됨')
        await send('이번 주 가용 시간: 480분')
        proposal = card(await send(f'작업 #{tid} 미뤄줘'), 'replan_card')['proposal_id']
        await request('POST', f'/proposals/{proposal}/approve')
        require((await request('GET', f'/tasks/{tid}'))['week_start'] is None, '승인 후 미배정 실패')
        await request('POST', f'/proposals/{proposal}/revert')
        require((await request('GET', f'/tasks/{tid}'))['week_start'] == str(monday), '되돌리기 실패')
        mark('Adjuster / 승인 / 거절 / 되돌리기')

        await send(f'작업 #{tid} 절반 했어')
        require((await request('GET', f'/tasks/{tid}'))['progress_percent'] == 50, '부분 완료 저장 실패')
        await send(f'작업 #{tid} 완료했어')
        require((await request('GET', f'/tasks/{tid}'))['status'] == 'done', '완료 저장 실패')
        reward = await request('GET', '/rewards')
        require(any(r['reward_type'] == 'task' and r['target_id'] == tid and r['cause_event_id'] is not None for r in reward['history']), '실제 보상 이벤트 누락')
        await send(f'작업 #{tid} 완료했어')
        require(await request('GET', '/rewards') == reward, '중복 작업 보상')
        response = await send(f'목표 #{gid} 달성했어')
        require((await request('GET', f'/goals/{gid}'))['status'] == 'done', '목표 완료 실패')
        require('새로운 목표' in response['content'], '후속 질문 누락')
        require((await request('GET', '/rewards'))['acorns'] == reward['acorns'] + 30, '목표 보상 불일치')
        mark('실행 기록 / 보상 / 목표 달성 및 후속 질문')

        # Learner 명시적 선호 / 원본 대화와 기억의 분리. Real 모드도 이 경로는 LLM을 호출하지 않는다.
        require(not await request('GET', '/memories'), '초기 기억이 비어 있지 않음')
        await send('난 저녁에 코딩이 더 잘돼')
        require(not await request('GET', '/memories'), '동의 전 선호 저장')
        require(card(await send('코딩은 30분씩 나눠서 추천해줘'), 'memory_panel') == {}, '기억 패널 계약 불일치')
        rows = await request('GET', '/memories')
        require(len(rows) == 1 and rows[0]['kind'] == 'stated' and rows[0]['scope'] == '코딩 작업', '명시적 기억 저장 실패')
        mid = rows[0]['id']
        await send('코딩은 30분씩 나눠서 추천해줘')
        require(len(await request('GET', '/memories')) == 1, '중복 기억 저장')
        await send(f'기억 #{mid} 꺼줘')
        require((await request('GET', '/memories'))[0]['status'] == 'off', '기억 끄기 실패')
        await send(f'기억 #{mid} 삭제')
        require(not await request('GET', '/memories'), '기억 삭제 실패')
        mark('Learner / 동의 / 저장 / 중복 방지 / 끄기 / 삭제')

        before = await request('GET', '/rewards')
        ref = card(await send('이번 주 나 어땠어?'), 'review_panel')
        require(ref['week_start'] == str(monday), '회고 주차 불일치')
        report = await request('GET', f'/reviews/weekly?week={monday}')
        require(report['metrics']['completed_task_count'] == 1 and report['narrative'], '회고 수치/서술 누락')
        require(any(r['task_id'] == tid for r in report['references']), '회고 근거 누락')
        require('달성 확인' in report['narrative'], '목표 달성 근거 누락')
        after = await request('GET', '/rewards')
        require(after['acorns'] == before['acorns'] + 3, '회고 보상 불일치')
        require(card(await send('회고 근거 알려줘'), 'review_panel') == ref, '회고 후속 대화 주차 불일치')
        require(await request('POST', '/reviews/weekly', json={'week_start': str(monday)}) == report, '회고 중복 생성')
        require(await request('GET', '/rewards') == after, '회고 보상 중복 지급')
        mark('Reflector / 회고 근거 / 저장 / 후속 대화 / 중복 보상 방지')
        if qa:
            from qa_scenarios import extra_cases, feedback_cases
            async def inspect_candidates():
                from app.db.session import SessionLocal
                from app.services.conversation_service import get_agent_state
                from app.agents.chat_state import ChatAgentState
                async with SessionLocal() as db:
                    snapshot = await get_agent_state(db, synthetic_user, cid)
                return ChatAgentState.from_storage(snapshot.agent_state).goal_context.state.candidates
            await extra_cases(request, send, card, require, today, monday, mark,
                              inspect_candidates=inspect_candidates if settings.ai_mode == 'real' else None)
            await feedback_cases(request,auth,card,require,today,monday,mark,quiet=quiet,turns=turns)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('mock', 'real'), default='mock')
    parser.add_argument('--max-calls', type=int, default=30)
    parser.add_argument('--qa', action='store_true', help='Run additional QA scenarios')
    parser.add_argument('--quiet', action='store_true', help='Do not print model text')
    parser.add_argument('--report', type=Path, help='Write sanitized JSON metrics (new file only)')
    args = parser.parse_args()
    report = args.report.resolve() if args.report else None
    if report and report.exists():
        parser.error('--report must name a new file')
    if not 1 <= args.max_calls <= 100:
        parser.error('--max-calls must be 1..100')
    os.chdir(API_ROOT)
    sys.path.insert(0, str(API_ROOT))
    budget = None
    metrics = None
    marks = []
    turns = []
    start = time.perf_counter()
    passed = False
    failure = None
    try:
        with TemporaryDirectory(prefix='aimo-smoke-') as temp, ExitStack() as stack:
            db_path = Path(temp) / 'smoke.db'
            env = isolated_env(db_path, args.mode, secrets.token_hex(32))
            # Must run before importing any app module (engine/settings are cached at import).
            stack.enter_context(patch.dict(os.environ, env))
            from app.config import get_settings
            settings = get_settings()
            require(settings.database_url == env['DATABASE_URL'], '임시 DB 설정 불일치')
            require(settings.ai_mode == args.mode and settings.enable_integrated_chat and not settings.enable_dev_routes, '실행 설정 불일치')
            if args.mode == 'real':
                require(all(x.strip() for x in (settings.openai_api_key, settings.openai_base_url, settings.openai_model)), 'OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL 설정 필요')
            from alembic import command
            from alembic.config import Config
            command.upgrade(Config(str(API_ROOT / 'alembic.ini')), 'head')
            from app.db.session import engine
            from app.main import app
            from app.agents import llm_client, agent_llm, goal_setting, planner
            budget = CallBudget(0 if args.mode == 'mock' else args.max_calls, llm_client.get_client, llm_client.LLMError)
            from qa_metrics import Metrics
            metrics = Metrics(0 if args.mode == 'mock' else args.max_calls, llm_client.LLMError)
            for module in (llm_client, agent_llm, goal_setting, planner):
                def measured_factory(stage=module.__name__.rsplit('.', 1)[-1]):
                    return metrics.wrap(budget(), stage)
                stack.enter_context(patch.object(module, 'get_client', measured_factory))
            async def run():
                try:
                    await journey(app, settings, qa=args.qa, quiet=args.quiet, marks=marks, turns=turns)
                finally:
                    await engine.dispose()
            asyncio.run(run())
            require(budget.denied == 0 and metrics.denied == 0, '허용된 LLM 호출 한도를 초과하려는 요청이 발생했습니다.')
            require(args.mode != 'real' or metrics.attempts > 0, '실제 LLM 호출 없이 종료됨')
            print(f'[PASS] {args.mode} smoke check / LLM 호출 시도 {budget.used}회')
        passed = True
    except CheckFailed as exc:
        failure = "assertion"
        print('[FAIL]', exc, file=sys.stderr)
    except ModuleNotFoundError as exc:
        failure = "missing_dependency"
        print('[FAIL] 필요한 모듈을 불러오지 못했습니다:', exc.name, file=sys.stderr)
    except Exception as exc:
        failure = type(exc).__name__
        # Never print provider errors containing credentials or configured DB URLs.
        print('[FAIL] 실행 오류:', type(exc).__name__, file=sys.stderr)
    finally:
        if budget is not None:
            print('LLM 호출 시도:', budget.used)
        if report:
            from qa_metrics import Metrics
            summary = (metrics or Metrics(0, RuntimeError)).summary()
            payload = {"mode": args.mode, "qa": args.qa, "passed": passed, "failure": failure,
                       "cases_passed": marks, "chat_seconds": turns, "client_attempts": budget.used if budget else 0,
                       "client_denied": budget.denied if budget else 0,
                       "elapsed_seconds": round(time.perf_counter()-start, 4), **summary}
            with report.open('x', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
