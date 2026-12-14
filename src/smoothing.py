from collections import Counter, deque


def _overlap(a, b):
    """Return the fraction of the combined box area shared by both boxes."""
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    total = sum((x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in (a, b))
    return intersection / max(1, total - intersection)


class DetectionSmoother:
    def __init__(self, frames):
        self.frames = max(1, frames)
        self.tracks = []

    def update(self, detections):
        if self.frames == 1:
            return detections

        # Match nearby boxes even when the predicted letter changes briefly.
        remaining = list(detections)
        visible = []
        active = []
        for history, previous, misses in self.tracks:
            match = max(remaining, key=lambda d: _overlap(previous["bbox"], d["bbox"]), default=None)
            if match is None or _overlap(previous["bbox"], match["bbox"]) < 0.2:
                if misses < 2 and sum(d["label"] == previous["label"] for d in history) >= 2:
                    active.append((history, previous, misses + 1))
                    visible.append(previous)
                continue

            remaining.remove(match)
            history.append(match)
            votes = Counter(d["label"] for d in history)
            label = max(votes, key=lambda name: (votes[name], name == previous["label"]))
            samples = [d for d in history if d["label"] == label]
            # Give the newest position more weight so the box follows a moving hand.
            box = tuple(round(0.4 * a + 0.6 * b) for a, b in zip(previous["bbox"], match["bbox"]))
            result = dict(samples[-1], bbox=box, conf=sum(d["conf"] for d in samples) / len(samples))
            active.append((history, result, 0))
            if len(samples) >= 2:
                visible.append(result)

        # Wait for a second observation before displaying a new sign.
        for det in remaining:
            active.append((deque([det], maxlen=self.frames), det, 0))
        self.tracks = active
        return sorted(visible, key=lambda d: d["conf"], reverse=True)
