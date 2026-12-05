import asyncio

import pytest
from sqlalchemy import text

from app.db.session import engine
from app.worker import WORKER_ADVISORY_LOCK_KEY, run_embedded_worker


async def _worker_lock_backend_pid() -> int | None:
    class_id = WORKER_ADVISORY_LOCK_KEY >> 32
    object_id = WORKER_ADVISORY_LOCK_KEY & 0xFFFFFFFF
    async with engine.connect() as observer:
        return await observer.scalar(
            text(
                "SELECT pid FROM pg_locks "
                "WHERE locktype = 'advisory' AND granted "
                "AND classid = :class_id AND objid = :object_id "
                "AND objsubid = 1 AND pid <> pg_backend_pid() "
                "ORDER BY pid LIMIT 1"
            ),
            {"class_id": class_id, "object_id": object_id},
        )


async def _try_acquire_lock_from_another_session() -> bool:
    async with engine.connect() as observer:
        acquired = await observer.scalar(
            text("SELECT pg_try_advisory_lock(:lock_key)"),
            {"lock_key": WORKER_ADVISORY_LOCK_KEY},
        )
        await observer.commit()
        if acquired:
            await observer.execute(
                text("SELECT pg_advisory_unlock(:lock_key)"),
                {"lock_key": WORKER_ADVISORY_LOCK_KEY},
            )
            await observer.commit()
        return bool(acquired)


async def _wait_for_worker_lock_backend() -> int:
    deadline = asyncio.get_running_loop().time() + 5
    while asyncio.get_running_loop().time() < deadline:
        pid = await _worker_lock_backend_pid()
        if pid is not None:
            return pid
        await asyncio.sleep(0.01)
    raise AssertionError("PostgreSQL did not expose the embedded worker advisory lock")


@pytest.mark.asyncio
async def test_worker_lock_survives_transaction_commit_and_releases_on_clean_shutdown(
    monkeypatch,
):
    stop_event = asyncio.Event()
    worker_started = asyncio.Event()

    async def fake_run_forever(*, worker_id, handlers, stop_event):
        worker_started.set()
        await stop_event.wait()

    monkeypatch.setattr("app.worker.run_forever", fake_run_forever)

    worker_task = asyncio.create_task(run_embedded_worker(stop_event))
    await asyncio.wait_for(worker_started.wait(), timeout=5)

    lock_pid = await _wait_for_worker_lock_backend()
    async with engine.connect() as observer:
        transaction_start = await observer.scalar(
            text("SELECT xact_start FROM pg_stat_activity WHERE pid = :pid"),
            {"pid": lock_pid},
        )
        acquired_by_observer = await observer.scalar(
            text("SELECT pg_try_advisory_lock(:lock_key)"),
            {"lock_key": WORKER_ADVISORY_LOCK_KEY},
        )
        await observer.commit()

    assert transaction_start is None
    assert acquired_by_observer is False

    stop_event.set()
    await asyncio.wait_for(worker_task, timeout=5)

    assert await _try_acquire_lock_from_another_session() is True


@pytest.mark.asyncio
async def test_worker_reacquires_lock_after_lock_connection_is_terminated(monkeypatch):
    first_worker_cancelled = asyncio.Event()
    second_worker_started = asyncio.Event()
    stop_event = asyncio.Event()
    run_count = 0

    async def fake_run_forever(*, worker_id, handlers, stop_event):
        nonlocal run_count
        run_count += 1
        if run_count == 1:
            try:
                await asyncio.Event().wait()
            finally:
                first_worker_cancelled.set()
        second_worker_started.set()
        await stop_event.wait()

    monkeypatch.setattr("app.worker.run_forever", fake_run_forever)
    monkeypatch.setattr("app.worker.WORKER_LOCK_HEALTHCHECK_SECONDS", 0.05)
    monkeypatch.setattr("app.worker.WORKER_LOCK_RETRY_SECONDS", 0.01)

    worker_task = asyncio.create_task(run_embedded_worker(stop_event))
    first_lock_pid = await _wait_for_worker_lock_backend()
    async with engine.connect() as observer:
        terminated = await observer.scalar(
            text("SELECT pg_terminate_backend(:pid)"),
            {"pid": first_lock_pid},
        )
        await observer.commit()

    assert terminated is True
    await asyncio.wait_for(first_worker_cancelled.wait(), timeout=5)

    # The first lock session was killed by PostgreSQL. The worker must reconnect
    # and acquire a new session-level lock before resuming the consumer.
    await asyncio.wait_for(second_worker_started.wait(), timeout=5)
    assert run_count == 2
    assert await _try_acquire_lock_from_another_session() is False

    stop_event.set()
    await asyncio.wait_for(worker_task, timeout=5)

    assert await _try_acquire_lock_from_another_session() is True


@pytest.mark.asyncio
async def test_only_one_embedded_worker_holds_the_postgres_lock(monkeypatch):
    first_stop = asyncio.Event()
    second_stop = asyncio.Event()
    first_started = asyncio.Event()
    second_waiting_for_lock = asyncio.Event()
    worker_calls = []

    from app.worker import _wait_or_stop

    async def observe_second_worker_wait(stop_event, timeout):
        if stop_event is second_stop:
            second_waiting_for_lock.set()
        await _wait_or_stop(stop_event, timeout)

    async def fake_run_forever(*, worker_id, handlers, stop_event):
        worker_calls.append(worker_id)
        first_started.set()
        await stop_event.wait()

    monkeypatch.setattr("app.worker.run_forever", fake_run_forever)
    monkeypatch.setattr("app.worker._wait_or_stop", observe_second_worker_wait)
    monkeypatch.setattr("app.worker.WORKER_LOCK_RETRY_SECONDS", 0.01)

    first = asyncio.create_task(run_embedded_worker(first_stop))
    await asyncio.wait_for(first_started.wait(), timeout=5)

    second = asyncio.create_task(run_embedded_worker(second_stop))
    await asyncio.wait_for(second_waiting_for_lock.wait(), timeout=5)

    assert len(worker_calls) == 1
    assert await _try_acquire_lock_from_another_session() is False

    second_stop.set()
    first_stop.set()
    await asyncio.wait_for(asyncio.gather(first, second), timeout=5)

    assert len(worker_calls) == 1
    assert await _try_acquire_lock_from_another_session() is True
