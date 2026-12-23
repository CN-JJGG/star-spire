"""Frame buffer bounds: frames acknowledged by the client are released on poll.

Only unread frames are retained, bounded by BUFFER_LIMIT. A `route` frame carries
the whole act chart plus every relic and support slot, so keeping the full history
would retain tens of megabytes per session.
"""
from __future__ import annotations

import asyncio
import json
import unittest

from slay_web import session


def route_frame(index: int, nodes: int = 28) -> dict:
    """A route frame shaped like a real mid-game journey."""
    return {
        "event": "route",
        "seq": index,
        "credits": 1840,
        "creditFloor": 0,
        "chart": [{"id": 1000 + i, "layer": i % 8, "lane": i % 3, "name": f"第{i}层 · 任务航线",
                   "kind": "battle", "state": "open", "next": [1001 + i]} for i in range(nodes)],
        "relics": [{"name": f"军需品{i}", "icon": "icons/x.png", "detail": "说明" * 30} for i in range(14)],
        "supplies": [{"name": f"消耗品{i}", "icon": "icons/y.png", "detail": "说明"} for i in range(6)],
    }


class FrameBufferTest(unittest.IsolatedAsyncioTestCase):
    async def test_polling_client_releases_the_frames_it_consumed(self):
        item = session.Session("long", "journey", None, None, True)
        await item.start()
        item.frames.clear()
        item.next = 0
        cursor = 0
        for index in range(2000):
            item.push(route_frame(index))
            batch = await item.poll(cursor, 0)
            self.assertEqual(len(batch), 1)
            cursor = item.next
        # The steady state is "the frames nobody has read yet", not the last BUFFER_LIMIT.
        self.assertLessEqual(len(item.frames), 1)
        self.assertEqual(item.next, 2000)

    async def test_a_client_that_stops_polling_still_cannot_grow_past_the_limit(self):
        item = session.Session("long", "journey", None, None, True)
        await item.start()
        item.frames.clear()
        item.next = 0
        for index in range(session.BUFFER_LIMIT + 500):
            item.push(route_frame(index))
        self.assertEqual(len(item.frames), session.BUFFER_LIMIT)
        # seq never rewinds, so the cursor still addresses the retained window.
        self.assertEqual(item.next, session.BUFFER_LIMIT + 500)
        batch = await item.poll(item.next - 3, 0)
        self.assertEqual([frame["seq"] for frame in batch], [session.BUFFER_LIMIT + 497,
                                                             session.BUFFER_LIMIT + 498,
                                                             session.BUFFER_LIMIT + 499])

    async def test_lagging_cursor_still_receives_the_retained_window(self):
        item = session.Session("long", "journey", None, None, True)
        await item.start()
        item.frames.clear()
        item.next = 0
        for index in range(10):
            item.push(route_frame(index))
        # after=4: the client lost 0..3 and must still get 4..9 in order.
        batch = await item.poll(4, 0)
        self.assertEqual([frame["seq"] for frame in batch], list(range(4, 10)))
        self.assertEqual(len(item.frames), 6)          # 0..3 released, 4..9 still unread
        batch = await item.poll(item.next, 0)
        self.assertEqual(batch, [])
        self.assertEqual(item.frames, [])

    async def test_repeated_cursor_after_a_lost_response_does_not_drop_frames(self):
        item = session.Session("long", "journey", None, None, True)
        await item.start()
        item.frames.clear()
        item.next = 0
        item.push(route_frame(0))
        item.push(route_frame(1))
        first = await item.poll(0, 0)                  # response lost on the wire
        self.assertEqual([frame["seq"] for frame in first], [0, 1])
        again = await item.poll(0, 0)                  # same cursor: same frames
        self.assertEqual([frame["seq"] for frame in again], [0, 1])
        self.assertEqual(await item.poll(2, 0), [])
        self.assertEqual(item.frames, [])

    async def test_closed_session_reports_closed_once_the_client_is_caught_up(self):
        item = session.Session("long", "journey", None, None, True)
        await item.start()
        item.frames.clear()
        item.next = 0
        item.push(route_frame(0))
        item._finish(0)
        self.assertEqual(len(await item.poll(0, 0)), 2)   # route + closed
        with self.assertRaises(session.Closed):
            await item.poll(item.next, 0)

    async def test_a_cursor_past_the_buffer_reads_nothing_and_normal_polling_resumes(self):
        item = session.Session("long", "journey", None, None, True)
        await item.start()
        item.frames.clear()
        item.next = 0
        for index in range(5):
            item.push(route_frame(index))
        # The old read() returned nothing for this cursor too: the client claims to be ahead.
        self.assertEqual(await item.poll(99, 0), [])
        self.assertEqual(item.frames, [])
        item.push(route_frame(5))
        self.assertEqual(await item.poll(6, 0), [])
        item.push(route_frame(6))
        self.assertEqual([frame["seq"] for frame in await item.poll(6, 0)], [6])


if __name__ == "__main__":
    unittest.main()
