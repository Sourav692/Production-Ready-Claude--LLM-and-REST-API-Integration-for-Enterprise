import asyncio
import pytest
from budget_admission_demo import Budget
from backpressure_demo import Gate, Overloaded

def test_reservation_and_unknown_cost():
    b=Budget(10000)
    assert b.reserve("a",6000)
    assert not b.reserve("b",6000)
    b.settle("a",4000)
    b.settle("a",4000)
    assert b.reserve("b",6000)
    b.unknown("b")
    assert not b.reserve("c",1)
    b.settle("b",5000)
    assert b.spent==9000 and not b.pending
    assert b.reserve("c",1000)
    b.settle("c",0)
    assert b.spent==9000

def test_duplicate_and_overrun(capsys):
    b=Budget(100)
    assert b.reserve("a",50)
    with pytest.raises(ValueError):b.reserve("a",50)
    b.settle("a",110)
    assert b.spent==110 and "ALERT" in capsys.readouterr().out
    with pytest.raises(ValueError):b.settle("a",109)
    assert not b.reserve("b",1)
    with pytest.raises(ValueError):b.unknown("missing")

def test_bounded_queue_and_deadline():
    async def scenario():
        loop=asyncio.get_running_loop()
        gate=Gate(concurrency=1,waiting=1)
        entered=asyncio.Event()
        release=asyncio.Event()
        started=[]
        async def work(name):
            started.append(name)
            entered.set()
            await release.wait()
            return name
        a=asyncio.create_task(gate.run(lambda:work("a"),loop.time()+5))
        await asyncio.wait_for(entered.wait(),1)
        b=asyncio.create_task(gate.run(lambda:work("b"),loop.time()+0.15))
        await asyncio.sleep(0)
        with pytest.raises(Overloaded):await gate.run(lambda:work("c"),loop.time()+5)
        with pytest.raises(TimeoutError):await b
        assert started==["a"]
        release.set()
        assert await a=="a"
        assert gate.admitted==0
        assert await gate.run(lambda:work("d"),loop.time()+1)=="d"
    asyncio.run(scenario())

def test_permit_released_on_exception_and_expired_request():
    async def scenario():
        gate=Gate(concurrency=1,waiting=0)
        loop=asyncio.get_running_loop()
        async def fail():raise RuntimeError("mock failure")
        async def ok():return "ok"
        with pytest.raises(RuntimeError):await gate.run(fail,loop.time()+1)
        assert gate.admitted==0
        with pytest.raises(TimeoutError):await gate.run(ok,loop.time()-1)
        assert await gate.run(ok,loop.time()+1)=="ok"
    asyncio.run(scenario())
