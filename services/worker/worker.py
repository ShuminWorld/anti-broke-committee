"""ABC worker process. M0 registers no scheduled jobs."""

import signal


def main() -> None:
    shutdown = {signal.SIGINT, signal.SIGTERM}
    signal.pthread_sigmask(signal.SIG_BLOCK, shutdown)
    print("ABC worker ready")
    signal.sigwait(shutdown)
    print("ABC worker stopped")


if __name__ == "__main__":
    main()
