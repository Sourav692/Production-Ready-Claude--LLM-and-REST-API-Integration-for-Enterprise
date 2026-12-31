import asyncio
from dataclasses import replace
import pytest
from stream_replay_demo import Event,Journal,Reducer
from graceful_drain_demo import DrainGate,Draining

def test_stream_replay_reconnect_and_duplicate():
    owner=("bank-a","alice")
    j=Journal("s",owner)
    a=j.append("delta","One ")
    b=j.append("delta","two")
    end=j.append("done")
    c=Reducer("s")
    c.apply(a)
    assert c.complete_text is None
    assert j.replay(owner,1)==(b,end)
    for e in j.replay(owner,1):c.apply(e)
    c.apply(b)
    assert c.complete_text=="One two" and len(c.applied)==3

def test_stream_replay_owner_expiry_cursor():
    owner=("bank-a","alice")
    j=Journal("s",owner)
    j.append("delta","A")
    for wrong in [("bank-b","alice"),("bank-a","bob")]:
        with pytest.raises(PermissionError):j.replay(wrong,0)
    for cursor in [-1,2,True]:
        with pytest.raises(ValueError):j.replay(owner,cursor)
    j.expired=True
    with pytest.raises(LookupError):j.replay(owner,0)

def test_stream_replay_gap_conflict_wrong_generation():
    c=Reducer("s")
    a=Event("s",1,"delta","A")
    for e in [Event("s",2,"delta","B"),Event("other",1,"delta","A")]:
        with pytest.raises(ValueError):c.apply(e)
    assert not c.applied
    c.apply(a)
    with pytest.raises(ValueError):c.apply(replace(a,text="X"))
    assert c.draft=="A" and len(c.applied)==1

def test_stream_replay_error_never_complete_and_terminal():
    j=Journal("s",("A","alice"))
    c=Reducer("s")
    for e in [j.append("delta","partial"),j.append("error","offline")]:c.apply(e)
    assert c.complete_text is None and c.state=="failed"
    with pytest.raises(ValueError):j.append("delta","late")
    with pytest.raises(ValueError):c.apply(Event("s",3,"done"))

def test_graceful_drain_timeout_then_finish():
    async def scenario():
        gate=DrainGate()
        entered,release=asyncio.Event(),asyncio.Event()
        async def work():
            async with gate.admitted():
                entered.set()
                await release.wait()
        task=asyncio.create_task(work())
        try:
            await asyncio.wait_for(entered.wait(),1)
            assert gate.active==1
            assert not await gate.drain(0.01)
            assert not gate.ready and gate.active==1
            with pytest.raises(Draining):
                async with gate.admitted():pass
            release.set()
            await task
            assert await gate.drain(1) and gate.active==0
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    asyncio.run(scenario())

def test_graceful_drain_cancellation_releases():
    async def scenario():
        gate=DrainGate()
        entered=asyncio.Event()
        async def work():
            async with gate.admitted():
                entered.set()
                await asyncio.Event().wait()
        task=asyncio.create_task(work())
        try:
            await asyncio.wait_for(entered.wait(),1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
            assert gate.active==0 and await gate.drain(0)
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    asyncio.run(scenario())

def test_graceful_drain_exception_releases():
    async def scenario():
        gate=DrainGate()
        with pytest.raises(RuntimeError):
            async with gate.admitted():raise RuntimeError("mock")
        assert gate.active==0
        assert await gate.drain(0)
    asyncio.run(scenario())
