"""Chooses live adapters or sample backends. The two are never combined."""
from __future__ import annotations

from . import config, member1, member2, member3
from .base import resolve

LIVE, DEMO = "live", "demo"

MEMBERS = {
    "member1": "Member 1 - PDF extraction",
    "member2": "Member 2 - Question answering",
    "member3": "Member 3 - Financial comparison",
}


class LiveBackends:
    mode = LIVE
    is_mock = False

    def _required(self, member: str):
        return {"member1": config.MEMBER1_EXTRACT, "member2": config.MEMBER2_ANSWER,
                "member3": config.MEMBER3_COMPARE}[member]

    def available(self, member: str) -> bool:
        return resolve(self._required(member))[0] is not None

    def describe(self, member: str) -> str:
        function, reason = resolve(self._required(member))
        if function is None:
            return reason
        return "Function found. Not proof of integration: verify end to end."

    def has_indexer(self) -> bool:
        target = config.MEMBER2_INDEX
        # A configured but broken indexer still counts, so its failure is shown.
        return bool(target.module and target.function)

    def extract(self, file_name, data):
        return member1.extract(file_name, data)

    def index(self, records):
        return member2.index(records)

    def answer(self, question):
        return member2.answer(question)

    def compare(self, metric_key, records, scenario=None):
        return member3.compare(metric_key, records)


def get_backends(mode: str):
    if mode == LIVE:
        return LiveBackends()
    if mode == DEMO:
        from sample_data.mock_backends import DemoBackends
        return DemoBackends()
    raise ValueError(f"Unknown mode {mode!r}")
