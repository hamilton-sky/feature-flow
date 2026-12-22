"""What a handler returns when the session must act: the line to print, and whether the step ran."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Result:
    line: str
    ran: bool = False
