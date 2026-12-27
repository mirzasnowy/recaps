"""Read the real RQ queue from inside the private API network."""

import json

from rq import Queue, Worker

from app.services.state import get_redis


def read_queue():
    connection = get_redis()
    if connection is None:
        raise SystemExit("Queue telemetry unavailable")
    queue = Queue("default", connection=connection)
    return {"depth": queue.count, "workers": Worker.count(queue=queue)}


if __name__ == "__main__":
    print(json.dumps(read_queue()))
