"""Adapter for Member 3 (metrics and financial comparison)."""
from . import config
from .base import Result, guarded_call


def prepare_args(metric_key: str, records: list[dict], scenario=None) -> tuple:
    # The live metrics package accepts only (metric_key, records); scenario is
    # reserved for the separate sample-data backend.
    return (metric_key, records)


def to_contract(raw):
    return raw


def compare(metric_key: str, records: list[dict], scenario=None) -> Result:
    return guarded_call(
        config.MEMBER3_COMPARE, to_contract,
        *prepare_args(metric_key, records, scenario)
    )
