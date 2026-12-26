class AppError(Exception):
    """An expected failure, with a stable code that clients and agents can act on."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
