from bisect import bisect_left


class SourceSpans:
    """Attach a finding only to windows that include its complete UTF-8 span."""

    def __init__(self, witnesses):
        self.witnesses = sorted(witnesses)
        self.starts = [start for start, _, _ in self.witnesses]

    def tags_for(self, chunk):
        start = (chunk["start_line"] - 1, chunk["start_column"])
        end = (chunk["end_line"] - 1, chunk["end_column"])
        tags = set()
        for i in range(bisect_left(self.starts, start), bisect_left(self.starts, end)):
            _, stop, kinds = self.witnesses[i]
            if stop <= end:
                tags.update(kinds)
        return sorted(tags)
