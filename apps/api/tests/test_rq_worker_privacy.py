import logging
from uuid import uuid4

from app.services.rq_worker import _JobFailureFilter


def test_rq_error_retains_job_id_without_arguments_or_exception_details():
    private_argument = "private-fixture"
    job_id = str(uuid4())
    record = logging.makeLogRecord(
        {
            "levelno": logging.ERROR,
            "msg": "Error: %s",
            "args": (private_argument,),
            "arguments": (private_argument,),
            "kwargs": {"fixture": private_argument},
            "exc_text": private_argument,
            "stack_info": private_argument,
            "job_id": job_id,
        }
    )
    assert _JobFailureFilter().filter(record)
    assert record.getMessage() == f"RQ job {job_id} failed"
    assert private_argument not in logging.Formatter().format(record)
    assert not hasattr(record, "arguments")
    assert not hasattr(record, "kwargs")


def test_rq_filter_preserves_operational_messages():
    record = logging.makeLogRecord({"levelno": logging.WARNING, "msg": "Redis unavailable"})
    assert _JobFailureFilter().filter(record)
    assert record.getMessage() == "Redis unavailable"
