"""Cost of moving around the phone app: Python time and bytes sent to the screen per step. A phone is roughly 5-10x slower than a PC.

    .venv\\Scripts\\python tools\\bench.py <data folder>      a copy: articles get marked as read
"""

import asyncio
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SABLJA_DATA_DIR"] = str(Path(sys.argv[1]).resolve())
os.environ["SABLJA_PHONE"] = "1"

import msgpack  # noqa: E402
from flet.messaging.connection import Connection  # noqa: E402
from flet.messaging.protocol import configure_encode_object_for_msgpack  # noqa: E402
from flet.messaging.session import Session  # noqa: E402
from flet.controls.base_control import BaseControl  # noqa: E402
from flet.controls.context import _context_page  # noqa: E402
from flet.pubsub.pubsub_hub import PubSubHub  # noqa: E402

from vesti import feeds, store  # noqa: E402
from vesti.ui import app as ui  # noqa: E402
from vesti.ui.phone import PhoneApp  # noqa: E402

encode = configure_encode_object_for_msgpack(BaseControl)


class Client(Connection):
    sent = 0

    def send_message(self, message):
        self.sent += len(msgpack.packb([message.action, message.body], default=encode))


async def main():
    feeds.refresh = lambda s: (0, {})                       # offline
    c = Client()
    c.loop, c.pubsubhub = asyncio.get_running_loop(), PubSubHub(asyncio.get_running_loop())
    session = Session(c)                                    # held: the page only has a weak reference
    page = session.page
    _context_page.set(page)
    page.width, page.height = 360, 760
    store.set_meta("updated", time.time())
    msgpack.packb(session.get_page_patch(), default=encode)  # encoding is what starts the change tracking
    await session.connect(c)
    app = PhoneApp(page)
    app.build()
    page.update()
    page.run_task(app.pics.pump)
    t = time.perf_counter()
    data = await asyncio.to_thread(app._compute)
    print(f"{'group and sort ' + str(len(data['arts'])) + ' articles':34}{(time.perf_counter() - t) * 1000:8.0f} ms")
    await app.reload()

    async def step(name, do):
        c.sent, t = 0, time.perf_counter()
        do()
        page.update()
        ms, first = (time.perf_counter() - t) * 1000, c.sent
        await asyncio.sleep(1.5)                            # pictures follow
        print(f"{name:34}{ms:8.0f} ms{first / 1024:10.0f} KB at once{(c.sent - first) / 1024:10.0f} KB after")
    await asyncio.sleep(3)

    async def idle(name, do, n=20):
        c.sent, t = 0, time.perf_counter()
        for _ in range(n):
            do()
        print(f"{name:34}{(time.perf_counter() - t) * 1000 / n:8.1f} ms each{c.sent / 1024 / n:7.0f} KB")
    for n in ("Latest", "Top", "Latest", "In depth", "Saved", "Search", "Top", "Sources"):
        await step("-> " + n, lambda: app.show(n))
    await step("back", app.back)
    app.show("Latest")
    page.update()
    await idle("update of the whole page", page.update)
    lst = app.views["Latest"].list
    await idle("update after a scroll event", lst.update)
    app.show("Top")
    page.update()
    a = app.views["Top"].order[1]
    await step("open an article", lambda: app.open(a))
    await step("back", app.back)
    sys.stdout.flush()
    os._exit(0)

asyncio.run(main())
