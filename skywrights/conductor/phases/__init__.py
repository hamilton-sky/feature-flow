"""The phases of a ticket and of the run, found through one registry."""

from skywrights.conductor.phases.ask import Ask
from skywrights.conductor.phases.base import Outcome, Phase
from skywrights.conductor.phases.build import Build
from skywrights.conductor.phases.final import Final
from skywrights.conductor.phases.review import Review
from skywrights.conductor.phases.test import Test

REGISTRY = {cls.name: cls for cls in (Build, Review, Ask, Test, Final)}

# Which phase may follow which. "" is between tickets (and the end of the run). A phase follows itself when it is handed out again: a retry,
# a send-back, the quality pass after the spec pass.
TRANSITIONS = {
    "": ("", "build", "test", "final"),
    "build": ("build", "review", "ask", ""),
    "review": ("review", "build", "ask", ""),
    "ask": ("ask", "build", "review"),
    "test": ("test", ""),
    "final": ("final", ""),
}

__all__ = ["REGISTRY", "TRANSITIONS", "Outcome", "Phase", "Build", "Review", "Ask", "Test", "Final"]
