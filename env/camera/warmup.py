"""Wait for newly attached camera streams without advancing simulation time."""

from time import monotonic


def frame_attempts(render):
    """Read once on a policy step. At reset allow extra renders during camera startup."""
    yield 0
    if render is None:
        return
    # Sensor attachment can outlast dozens of quick renders on a busy host.
    deadline = monotonic() + 30.
    attempt = 0
    while monotonic() < deadline:
        render()
        attempt += 1
        yield attempt
