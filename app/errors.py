"""Shared API error types."""


class ApiError(Exception):
    """Application HTTP error rendered with ErrorDetail envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        job_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.job_id = job_id
