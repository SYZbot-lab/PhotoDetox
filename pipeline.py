"""Keep a small number of tasks in flight without changing photo order."""
from collections import deque


def ordered(pool, fn, items, limit):
    if limit < 1:
        raise ValueError('invalid window size')
    pending = deque()
    try:
        for item in items:
            pending.append(pool.submit(fn,item))
            if len(pending) >= limit:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()
    finally:
        for task in pending:
            task.cancel()


def prefetch(items, capacity=100):
    """Read the next catalogue page while consumers work through the current one."""
    from queue import Queue, Full
    from threading import Event, Thread
    queue = Queue(maxsize=capacity)
    stop = Event()

    def put(item):
        while not stop.is_set():
            try:
                queue.put(item, timeout=.1)
                return True
            except Full:
                pass
        return False

    def produce():
        try:
            for item in items:
                if not put((True,item)) or stop.is_set():
                    return
        except Exception as error:
            put((False,error))
        finally:
            put((False,None))

    worker=Thread(target=produce,daemon=True)
    worker.start()
    try:
        while True:
            valid,value=queue.get()
            if not valid:
                if value is not None:
                    raise value
                break
            yield value
    finally:
        stop.set()
        worker.join()
