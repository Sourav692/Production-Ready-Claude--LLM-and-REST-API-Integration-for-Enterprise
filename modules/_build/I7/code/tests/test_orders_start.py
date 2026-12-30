"""The mock Orders API fills its table with the first request. A second request at that moment must not see half of it."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing


def test_nobody_sees_a_half_filled_table(tmp_path):
    from orders_api import connect, init_db

    def first_request(path):
        init_db(path)
        with closing(connect(path)) as db:
            return db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]

    with ThreadPoolExecutor(4) as pool:
        for n in range(10):
            assert set(pool.map(first_request, [str(tmp_path / f"{n}.db")] * 4)) == {250}
