"""The ``Clock`` port on the time of the host."""

import time


class SystemClock:
    """The ``Clock`` port on this host."""

    def now(self) -> float:
        """Give the current time.

        Returns:
            The Unix time in seconds.
        """
        return time.time()

    def sleep(self, seconds: float) -> None:
        """Wait.

        Args:
            seconds: The time to wait.
        """
        time.sleep(seconds)
