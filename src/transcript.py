class SignCapture:
    """Accept one sign per hold. A brief detection dropout is not a repeat."""

    HOLD_SECONDS = 0.6

    def __init__(self):
        self.candidate = None
        self.started = 0.0
        self.accepted = None

    def progress(self, now: float) -> float:
        if not self.candidate:
            return 0
        if self.candidate == self.accepted:
            return 1
        return min(1, (now - self.started) / self.HOLD_SECONDS)

    def update(self, sign: str | None, now: float) -> str | None:
        if sign != self.candidate:
            self.candidate = sign
            self.started = now
        elapsed = now - self.started
        if sign is None:
            if elapsed >= 0.35:
                self.accepted = None
        elif sign != self.accepted and elapsed >= self.HOLD_SECONDS:
            self.accepted = sign
            return sign
        return None


def format_sign(sign: str, mode: str, previous: str) -> str:
    if mode == "words" and previous and not previous.isspace():
        return " " + sign
    return sign
