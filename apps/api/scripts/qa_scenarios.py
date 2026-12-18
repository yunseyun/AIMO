"""Additional isolated API cases. A PASS requires a server state assertion, not an AI claim."""
from datetime import timedelta


async def extra_cases(request, send, card, require, today, monday, mark, *, inspect_candidates=None):
    # Existing completed goal is preserved. Seed a separate synthetic goal, no external data.
    next_week = monday + timedelta(days=7)
    goals_before = await request('GET','/goals')
    goal = await request('POST','/goals',expected=201,json={'title':'QA 코딩 연습', 'tasks':[
        {'title':'QA 코딩','est_minutes':120,'done_criteria':'테스트 실행','week_start':str(monday)},
        {'title':'QA 조사','est_minutes':120,'done_criteria':'자료 정리','week_start':str(monday)},
        {'title':'QA 코딩 후속','est_minutes':60,'done_criteria':'테스트 추가','week_start':str(next_week)}]})
    gid=goal['id']
    tasks=await request('GET','/tasks',params={'week_start':str(monday)})
    own={t['title']:t['id'] for t in tasks if t['goal_id']==gid}
    a,b=own['QA 코딩'],own['QA 조사']
    async def task(tid): return await request('GET',f'/tasks/{tid}')
    async def current(): return [await task(a),await task(b)]
    before=await current()
    rewards=await request('GET','/rewards')
    await send('이번 주 작업 보여줘')
    await send('그거 끝냈어')
    require(await current()==before,'대상이 모호한 보고가 저장됨')
    require(await request('GET','/rewards')==rewards,'모호한 보고의 보상 지급')
    mark('QA-03 모호한 대상 / 무변경')

    response=await send(f'작업 #{a} 절반 했어. 생각보다 오래 걸렸어')
    ref=card(response,'task_card')
    require((await task(a))['progress_percent']==50,'부분 진행 미반영')
    require(ref.get('progress_event_id') is not None,'실행 근거 누락')
    # The progress API returns events with actual_minutes and notes.
    history=await request('GET',f'/tasks/{a}/progress')
    event=next((e for e in history if e['id']==ref['progress_event_id']),None)
    require(event is not None and event['actual_minutes'] is None and event['note']=='생각보다 오래 걸렸어','정성 피드백에 실제 시간 생성 또는 누락')
    mark('QA-03 실제 시간 없는 정성적 피드백')

    await send(f'작업 #{a} 75% 했어. 이번 주 가용 시간: 60분')
    require((await task(a))['progress_percent']==75,'복합 발화 진행률 오류')
    require((await request('GET','/load',params={'week_start':str(monday)}))['available_minutes']==60,'복합 발화 가용 시간 오류')
    require((await task(b))==before[1],'승인 전 다른 작업 변경')
    mark('QA-03 명시적 복합 발화 / 최신 부하')

    # Negative/conditional request must not apply a schedule change, even when a prior card exists.
    response=await send(f'작업 #{b} 미뤄줘')
    pid=card(response,'replan_card')['proposal_id']
    unchanged=await current()
    await send('조정안 승인하지 마')
    require(await current()==unchanged,'부정 발화로 조정안 적용')
    require((await request('GET',f'/proposals/{pid}'))['status']=='pending','부정 발화로 승인/거절')
    await request('POST',f'/proposals/{pid}/reject')
    mark('QA-03 승인 우회 방지')

    # Old review stays frozen; new empty-week reports use only current active preferences.
    await send('코딩은 20분씩 나눠서 추천해줘')
    memories=await request('GET','/memories')
    require(len(memories)==1,'QA 기억 저장 오류')
    past=monday-timedelta(days=7)
    first=await send(f'{past} 주 회고하기')
    require('20분 단위' in first['content'],'활성 선호가 다음 행동에 반영되지 않음')
    await send(f"기억 #{memories[0]['id']} 삭제")
    earlier=monday-timedelta(days=14)
    second=await send(f'{earlier} 주 회고하기')
    require('20분 단위' not in second['content'],'삭제한 기억이 새 회고에 재사용됨')
    require('20분 단위' in (await request('GET',f'/reviews/weekly?week={past}'))['narrative'],'저장된 과거 회고가 변경됨')
    mark('QA-03 활성 기억 반영 / 삭제 후 새 회고에서 제외')

    # New goal discussion, no confirm action. Allow different natural questions; require no committed goal.
    saved=await request('GET','/goals')
    await send('이번 학기에 영어 공부도 하고 포트폴리오도 만들고 싶어')
    require(await request('GET','/goals')==saved,'복수 목표 수집 중 확정 저장')
    require(any(g['id']==gid for g in saved) and all(any(x['id']==g['id'] for x in saved) for g in goals_before),'기존 목표 소실')
    mark('QA-03 복수 목표 대화 / 확정 전 미저장')
    if inspect_candidates is not None:
        candidates = await inspect_candidates()
        require(len(candidates) == 2, 'Real 복수 목표 후보 수 불일치')
        titles = [c.title or '' for c in candidates]
        require(any('영어' in t for t in titles) and any('포트폴리오' in t for t in titles), 'Real 목표 후보 의미 불일치')
        require(all(c.deadline is None and c.deadline_status == 'unanswered' and c.completion_criteria is None for c in candidates), 'Real 미제공 기한/완료 기준 추측')
        mark('QA-03 Real 복수 목표 추출 / 미제공 필드 유지')


async def feedback_cases(request, auth, card, require, today, monday, mark, *, quiet, turns):
    """Independent synthetic user for the future-semester UI feedback."""
    from uuid import uuid4
    from time import perf_counter
    headers=auth(str(uuid4()))
    async def req(method,path,**kwargs):
        return await request(method,path,headers=headers,**kwargs)
    start=await req('POST','/chat/start',json={'request_id':str(uuid4())})
    cid=start['conversation_id']
    async def send(text,action=None):
        body={'conversation_id':cid,'message':text}
        if action is not None:
            body['action']=action
        started=perf_counter()
        try:
            result=await req('POST','/chat',json=body)
        finally:
            if turns is not None:
                turns.append(round(perf_counter()-started,4))
        if not quiet:
            print('사용자:',text,'\nAI:',result['content'])
        return result
    first=monday+timedelta(days=7)
    second=first+timedelta(days=7)
    end=first+timedelta(days=55)
    await send('학기 이름: 겨울방학')
    s=card(await send(f'{first.month}월 {first.day}일부터 {end.month}월 {end.day}일까지'),'semester_card')
    require(s['start_date']==str(first) and s['end_date']==str(end),'피드백 연도 추정 오류')
    await req('GET','/semesters/current',expected=404)
    saved=card(await send('학기 카드 확정',{'type':'confirm_semester_draft','draft_id':s['draft_id']}),'semester_card')
    sid=saved['semester_id']
    await req('PUT','/availability',json={'week_start':str(monday),'available_minutes':480,'source':'user'})
    require('어떤 목표' in (await send('목표 추가하고 싶어'))['content'],'목표 추가 버튼 오류')
    await send('백준 골드 만들기')
    await send('백준 골드5 달성')
    r=await send('겨울방학 끝나기 전까지')
    require(f'가용 시간 확인: {first}' in r['content'] and str(end) in r['content'] and not r['ui_blocks'],'미래 학기 기한/누락 시간 질문 오류')
    require(f'가용 시간 확인: {first}' in (await send('뭘 확인해?'))['content'],'가용 시간 재질문 오류')
    require(f'가용 시간 확인: {second}' in (await send('일주일에 10시간 정도'))['content'],'첫 주 시간 입력 후 다음 주 질문 오류')
    g=card(await send('6시간'),'goal_card')
    require(g['confirmable'] and len(g['goals'])==1 and g['goals'][0]['deadline']==str(end),'계획 자동 재개 오류')
    require(not await req('GET','/goals'),'카드 확정 전 목표 저장')
    for week,minutes in ((monday,480),(first,600),(second,360)):
        require((await req('GET','/load',params={'week_start':str(week)}))['available_minutes']==minutes,'가용 시간 주차 오류')
    await send('목표 카드 확정',{'type':'confirm_goal_draft','draft_id':g['draft_id']})
    require(len(await req('GET','/goals'))==1,'목표 카드 확정 실패')
    mark('피드백 / 미래 학기 날짜 / 상대 기한 / 주차별 가용 시간 / 계획 재개')
    before=await req('GET','/rewards')
    require('어떤 작업을 못 했나요' in (await send('못 했어'))['content'],'못 했어 버튼 오류')
    require('가용 시간' in (await send('계획 조정해 줘'))['content'],'계획 조정 버튼 오류')
    require(await req('GET','/rewards')==before,'버튼 확인 중 보상 지급')
    require(card(await send('코딩은 20분씩 나눠서 추천해줘'),'memory_panel')=={},'기억 패널 오류')
    require(len(await req('GET','/memories'))==1,'기억 목록 미연동')
    require(card(await send('이번 주 회고하기'),'review_panel')['week_start']==str(monday),'주간 회고 버튼 오류')
    require(bool((await req('GET','/reviews/weekly',params={'week':str(monday)}))['narrative']),'주간 회고 서술 미저장')
    after=await req('GET','/rewards')
    require('아직 학기가 시작하지 않았어요' in (await send('겨울방학 회고하기'))['content'],'학기 이름 회고 오류')
    require('아직 학기가 시작하지 않았어요' in (await send(f'학기 #{sid} 회고하기'))['content'],'학기 ID 회고 오류')
    require(await req('GET','/rewards')==after,'학기 회고 중 추가 보상')
    mark('피드백 / 빠른 버튼 / 기억 조회 / 주간 서술 저장 / 학기 회고')
