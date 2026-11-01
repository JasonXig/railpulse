"""Exception types raised by RailPulse.

Every error that RailPulse raises on purpose derives from :class:`RailPulseError`,
so callers such as the command-line interface can tell expected, user-facing
problems (a missing file, a malformed table) apart from programming errors.
"""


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
