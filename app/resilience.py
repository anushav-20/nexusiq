import time


def retry_call(fn, *args, attempts: int = 3, backoff: float = 0.5, retry_on=(Exception,), sleep=time.sleep, **kwargs):
    """Call fn, retrying on `retry_on` with exponential backoff. Returns (result, attempts_used); re-raises the last error."""
    for i in range(1, attempts + 1):
        try:
            return fn(*args, **kwargs), i
        except retry_on:
            if i == attempts:
                raise
            sleep(backoff * 2 ** (i - 1))
