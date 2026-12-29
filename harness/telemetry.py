"""Saves the refund agent's log: one line of JSON for each thing it did.

Strands writes the log by itself, using OTEL. This file turns that on and
sends the lines to the current run's log.jsonl.
"""

import os
from contextlib import contextmanager
from threading import Lock

# Strands reads this setting once, so it must be set before Strands starts.
os.environ["OTEL_SEMCONV_STABILITY_OPT_IN"] = "gen_ai_latest_experimental"

from strands.telemetry import StrandsTelemetry


class LogOutput:
    """Passes log lines to the current run's file. With no run, drops them."""

    file = None
    lock = Lock()  # two copies of the agent can finish a step at the same moment

    def write(self, text):
        with self.lock:
            if self.file:
                self.file.write(text)

    def flush(self):
        if self.file:
            self.file.flush()


def one_line(span):
    return span.to_json(indent=None) + "\n"


output = LogOutput()
telemetry = StrandsTelemetry().setup_console_exporter(out=output, formatter=one_line)


@contextmanager
def save_log(log_file):
    """Save everything the refund agent does inside the "with" block."""
    with open(log_file, "w", encoding="utf-8") as output.file:
        try:
            yield
        finally:
            telemetry.tracer_provider.force_flush()
            output.file = None
