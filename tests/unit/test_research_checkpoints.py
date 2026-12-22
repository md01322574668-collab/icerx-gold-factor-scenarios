"""Exercise the journal's disconnect and bounded retention behavior."""

import asyncio

import pytest

from icerx_gold.agents.checkpoints import MAX_FRAME_BYTES, CheckpointStore


def test_disconnect_does_not_cancel_producer_and_new_reader_follows_suffix():
    async def run():
        store = CheckpointStore()
        token, checkpoint = store.open()
        released = asyncio.Event()

        async def producer():
            checkpoint.append("first\n")
            await released.wait()
            checkpoint.append("second\n")
            checkpoint.terminate()

        task = asyncio.create_task(producer())
        original = checkpoint.read(0)
        assert await anext(original) == "id: 1\nfirst\n"
        await original.aclose()
        assert not task.cancelled()
        recovered = store.find(token)
        assert recovered is checkpoint
        released.set()
        assert [frame async for frame in recovered.read(1)] == ["id: 2\nsecond\n"]
        await task

    asyncio.run(run())


def test_capacity_expiration_and_frame_limit():
    store = CheckpointStore(capacity=1, ttl=0)
    token, checkpoint = store.open()
    with pytest.raises(OverflowError):
        store.open()
    with pytest.raises(ValueError):
        checkpoint.append("x" * (MAX_FRAME_BYTES + 1))
    checkpoint.terminate()
    assert store.find(token) is None
    assert store.open()[0] != token


def test_interrupted_journal_reports_failure_after_restart(tmp_path):
    from icerx_gold.agents.checkpoints import INTERRUPTED

    path = tmp_path / "events.sqlite"
    original = CheckpointStore(path=path)
    token, active = original.open()
    active.append("event: stage\ndata: {}\n\n")
    active.append("event: result\ndata: {}\n\n")
    recovered = CheckpointStore(path=path).find(token)
    assert recovered is not None and recovered.done
    assert recovered.frames == ["event: stage\ndata: {}\n\n", INTERRUPTED]
