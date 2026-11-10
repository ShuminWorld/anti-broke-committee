"""Bounded periodic work with graceful signal-aware shutdown."""

import signal
import threading

from abc_api.notifications import tick


def main():
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    print("ABC worker ready", flush=True)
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
