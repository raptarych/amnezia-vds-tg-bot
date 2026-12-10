from enum import Enum


class AccessActionAction(str, Enum):
    RECREATE = "recreate"
    RESTART = "restart"
    REVOKE = "revoke"

    def __str__(self) -> str:
        return str(self.value)
