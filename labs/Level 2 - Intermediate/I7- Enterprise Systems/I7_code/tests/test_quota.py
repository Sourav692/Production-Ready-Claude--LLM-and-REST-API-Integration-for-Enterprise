"""Step 6: leave the last ten percent of the Salesforce quota to the others."""
import httpx
import pytest


def page(used, limit=100_000):
    return httpx.Response(200, json={}, headers={"Sforce-Limit-Info": f"api-usage={used}/{limit}"})


def twice(vendor):
    async def go():
        await vendor.ask("GET", "/a")
        await vendor.ask("GET", "/b")
    return go()


@pytest.mark.parametrize("used, limit", [(41, 100_000), (89_999, 100_000), (899, 1000)])
def test_below_the_reserve_we_go_on(scripted, used, limit):
    _, sent = scripted([page(used, limit)] * 2, twice)
    assert len(sent) == 2


@pytest.mark.parametrize("used, limit", [(90_000, 100_000), (100_000, 100_000), (13_500, 15_000)])
def test_in_the_reserve_we_stop(scripted, used, limit):
    from enterprise import VendorError
    with pytest.raises(VendorError, match="paused"):
        scripted([page(used, limit)] * 2, twice)


def test_after_the_pause_we_look_again(scripted):
    from enterprise import VendorError
    now = [0]

    async def work(vendor):
        await vendor.ask("GET", "/a")
        now[0] = 299
        with pytest.raises(VendorError):
            await vendor.ask("GET", "/b")
        now[0] = 301
        await vendor.ask("GET", "/c")
        await vendor.ask("GET", "/d")

    _, sent = scripted([page(95_000), page(10), page(11)], work, clock=lambda: now[0])
    assert [r.url.path for r in sent] == ["/a", "/c", "/d"]


def test_a_refused_request_also_starts_the_pause(scripted):
    from enterprise import VendorError
    refused = httpx.Response(403, json=[{"message": "TotalRequests Limit exceeded.", "errorCode": "REQUEST_LIMIT_EXCEEDED"}])

    async def work(vendor):
        with pytest.raises(VendorError, match="403 REQUEST_LIMIT_EXCEEDED"):
            await vendor.ask("GET", "/a")
        with pytest.raises(VendorError, match="paused"):
            await vendor.ask("GET", "/b")

    _, sent = scripted([refused], work)
    assert len(sent) == 1  # a 403 is not repeated


def test_an_answer_without_the_header_is_fine(scripted):
    _, sent = scripted([httpx.Response(200, json={})] * 2, twice)
    assert len(sent) == 2
