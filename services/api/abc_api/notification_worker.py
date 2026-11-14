"""Bounded periodic work with graceful signal-aware shutdown."""

import os
import signal
import threading

from abc_api.collection_schedule import poll
from abc_api.notifications import tick
from abc_api.risk_schedule import poll as poll_risks


def main():
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    print("ABC worker ready", flush=True)
    if os.getenv("ABC_COLLECTION_ENABLED", "true").lower() == "true":
        threading.Thread(target=poll, args=(stop,), daemon=True).start()
        threading.Thread(target=poll_risks, args=(stop,), daemon=True).start()
    while not stop.is_set():
        try:
            tick()
        except Exception:
            # Exception text may carry a URL or credential. Never log it.
            print("ABC notification cycle failed", flush=True)
        stop.wait(30)
    print("ABC worker stopped", flush=True)


if __name__ == "__main__":
    main()
