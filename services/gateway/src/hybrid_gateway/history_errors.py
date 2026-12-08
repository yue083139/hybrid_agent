"""固定會話錯誤不攜帶內容、密鑰或底層例外。"""

STATUS = {
    "CONVERSATION_NOT_FOUND": 404,
    "TURN_NOT_FOUND": 404,
    "TURN_NOT_COMPLETED": 409,
    "REVISION_CONFLICT": 409,
    "CONVERSATION_BUSY": 409,
    "REQUEST_CONFLICT": 409,
    "REQUEST_OUTCOME_UNKNOWN": 409,
    "CONTEXT_LIMIT": 413,
    "HISTORY_LIMIT": 429,
    "PROVIDER_ERROR": 502,
    "KEY_NOT_CONFIGURED": 409,
    "PROVIDER_DISABLED": 409,
    "PROVIDER_CONTROLS_UNAVAILABLE": 503,
    "OVERRIDE_STALE": 409,
    "OVERRIDE_CONFIRMATION_REQUIRED": 422,
    "HISTORY_CONFIRMATION_REQUIRED": 422,
}


class HistoryError(Exception):
    def __init__(self, code="HISTORY_UNAVAILABLE"):
        self.code = code
        self.status = STATUS.get(code, 503)
        super().__init__(code)
