"""What runs next: one ticket at a time or a batch, and the one end of run."""

from skywrights.conductor.schedulers.batch import BatchScheduler
from skywrights.conductor.schedulers.end import EndOfRun
from skywrights.conductor.schedulers.serial import SerialScheduler

__all__ = ["BatchScheduler", "EndOfRun", "SerialScheduler"]
