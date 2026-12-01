"""Exception types raised by RailPulse.

Every error that RailPulse raises on purpose derives from :class:`RailPulseError`,
so callers such as the command-line interface can tell expected, user-facing
problems (a missing file, a malformed table) apart from programming errors.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from railpulse.data_validation import ValidationReport


class RailPulseError(Exception):
    """Base class for errors that RailPulse raises deliberately."""


class FeedLoadError(RailPulseError):
    """A GTFS feed could not be opened, or one of its files could not be read."""


class MissingTableError(FeedLoadError):
    """One or more required GTFS files are missing from a feed.

    Attributes:
        missing_files: Names of the missing files, such as ``("stops.txt",)``,
            in the order RailPulse reports required tables.
    """

    def __init__(self, message: str, missing_files: tuple[str, ...]) -> None:
        super().__init__(message)
        self.missing_files = missing_files


class InvalidTimeError(RailPulseError, ValueError):
    """A value is not a valid GTFS time, or seconds can't be written as one.

    It is also a :class:`ValueError`, so code that only expects standard
    exceptions can still catch it.
    """


class NetworkError(RailPulseError):
    """A network question can't be answered, such as a route between stops that
    aren't connected or a stop that isn't in the network."""


class FeedValidationError(RailPulseError):
    """A loaded GTFS feed has problems that make it unsafe to analyze.

    Attributes:
        report: The full validation report, including warnings.
    """

    def __init__(self, message: str, report: ValidationReport) -> None:
        super().__init__(message)
        self.report = report
