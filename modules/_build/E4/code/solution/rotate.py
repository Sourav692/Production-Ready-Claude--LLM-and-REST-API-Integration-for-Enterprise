"""Changes the secret of the worker while it works, and counts failed requests.

python rotate.py                  the planned way: new secret, deploy, look, revoke
python rotate.py --revoke-first   the order for a leak: the old secret dies at once

It uses an Orders API of its own. Its tokens live 4 seconds, so that you do not have to wait a minute."""
import argparse
import asyncio
import logging
import time

import httpx

import orders_auth
from crm_client import CRMClient
from lab_server import log_in, orders_server
from token_client import TokenError, orders_http

CLIENT, TOKEN_SECONDS = "resolvedesk-refunds", 4
start = time.monotonic()
results: list[tuple[float, bool]] = []  # when, and whether it worked


def say(text: str) -> None:
    print(f"{time.monotonic() - start:5.1f} s  {text}", flush=True)


async def worker(url: str) -> None:
    """Reads its secret once, when it starts, like the real one. Then asks for an order again and again."""
    async with orders_http(url) as http:
        orders = CRMClient(http, max_attempts=1)
        while True:
            try:
                await orders.get_order("ord_0001")
                results.append((time.monotonic(), True))
            except (httpx.HTTPError, TokenError):
                results.append((time.monotonic(), False))
            await asyncio.sleep(0.05)


async def deploy(url: str, old: asyncio.Task) -> asyncio.Task:
    """Start the new worker first. Stop the old one when the new one works."""
    new = asyncio.create_task(worker(url))
    await asyncio.sleep(1)
    old.cancel()
    return new


def revoke(path: str) -> None:
    say(f"revoked: {orders_auth.revoke_old(path, CLIENT)} old secret")


async def main(revoke_first: bool) -> None:
    with orders_server(TOKEN_SECONDS) as (url, path):
        now = asyncio.create_task(worker(url))
        say("the worker runs with the old secret")
        await asyncio.sleep(1)
        log_in(path)
        say("there is a new secret. Both work")
        if revoke_first:
            revoke(path)
            await asyncio.sleep(TOKEN_SECONDS + 1)  # somebody has to build and deploy
            now = await deploy(url, now)
            say("the worker runs with the new secret")
        else:
            now = await deploy(url, now)
            say("the worker runs with the new secret")
            deployed = time.time()
            await asyncio.sleep(TOKEN_SECONDS)  # longer than any program keeps a token
            old = orders_auth.last_logins(path, CLIENT)[0]
            if old > deployed:
                raise SystemExit("Somebody still uses the old secret. Find out who, and do not revoke it.")
            say("nobody has used the old secret since then")
            revoke(path)
        await asyncio.sleep(TOKEN_SECONDS)
        now.cancel()
    bad = [when for when, ok in results if not ok]
    say(f"{len(results)} requests, {len(bad)} failed" + (f", all between {bad[0] - start:.1f} s and {bad[-1] - start:.1f} s" if bad else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--revoke-first", action="store_true")
    logging.basicConfig(level=logging.CRITICAL)
    asyncio.run(main(parser.parse_args().revoke_first))
