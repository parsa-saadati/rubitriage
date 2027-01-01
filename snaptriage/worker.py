import argparse
import logging
import tempfile
import time
from pathlib import Path

from . import github, model_triage, queue, retrieval, usage, vision


def process_one(ticket_id=None):
    job = queue.claim(ticket_id)
    if job is None:
        return False
    if job.get("finished"):
        return True
    context = usage.current_job.set(job)
    try:
        with queue.heartbeat(job):
            if model_triage.demo_mode():
                time.sleep(0.55)
            if job["stage"] == "log":
                result = {"lines": len(job["log_text"].splitlines())}
            elif job["stage"] == "image":
                result = vision.extract(bytes(job["image_data"]), job["image_mime"])
            elif job["stage"] == "search":
                result = retrieval.search(job)
            else:
                result = model_triage.analyze(job)
        queue.finish(job, result)
    except vision.ProviderError as exc:
        # On the hosted portal, reserve the second call for triage even when
        # reading the attachment failed. The original stays visible to support.
        retryable = exc.retryable and not (ticket_id and job["stage"] == "image")
        delay = queue.failure(job, exc.code, retryable=retryable, retry_after=exc.retry_after)
        if ticket_id and delay is not None and delay <= 2:
            # The lease and transaction are already released. Complete the
            # scheduled retry even if the ambassador has left the page.
            time.sleep(delay)
    except Exception as exc:
        logging.error(
            "ticket=%s stage=%s error=%s",
            job["ticket_id"],
            job["stage"],
            type(exc).__name__,
        )
        queue.failure(job, "processing_error", retryable=True)
    finally:
        usage.current_job.reset(context)
    return True


def process_ticket(ticket_id):
    """Run only this ticket's leased stages during a serverless invocation."""
    # Four stages at most, plus one bounded retry.
    for _ in range(5):
        if not process_one(str(ticket_id)):
            break


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Process at most one durable stage")
    args = parser.parse_args()
    heartbeat_at = 0
    while True:
        if not args.once and time.monotonic() >= heartbeat_at:
            (Path(tempfile.gettempdir()) / "snaptriage-worker").touch()
            heartbeat_at = time.monotonic() + 5
        processed = process_one()
        delivered = github.run_one()
        if args.once:
            return
        if not processed and not delivered:
            time.sleep(0.5)


if __name__ == "__main__":
    main()
