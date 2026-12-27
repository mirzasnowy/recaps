"""Keep operational job identifiers without logging job arguments."""

import logging
from uuid import UUID

from rq import Worker


class _JobFailureFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # RQ attaches job_id to its job exception record, including when
        # the job cannot be deserialized. Keep its retry handling intact.
        if record.levelno >= logging.ERROR and hasattr(record, "job_id"):
            try:
                job_id = str(UUID(record.job_id))
            except (AttributeError, TypeError, ValueError):
                job_id = "unknown"
            record.msg = "RQ job %s failed"
            record.args = (job_id,)
            record.exc_info = record.exc_text = record.stack_info = None
            for field in ("arguments", "kwargs"):
                record.__dict__.pop(field, None)
        return True


_job_failures = _JobFailureFilter()


class PrivateWorker(Worker):
    def __init__(self, *args, **kwargs):
        # Older queued jobs can still have descriptions that contain IDs.
        kwargs["log_job_description"] = False
        super().__init__(*args, **kwargs)
        self.log.addFilter(_job_failures)
