"""Adapter for Member 1 (real data_ingestion1 PDF extraction)."""
from . import config
from .base import Result, guarded_call


def prepare_args(file_name: str, pdf_bytes: bytes) -> tuple:
    return (file_name, pdf_bytes)


def to_contract(raw):
    return raw


def extract(file_name: str, pdf_bytes: bytes) -> Result:
    return guarded_call(config.MEMBER1_EXTRACT, to_contract, *prepare_args(file_name, pdf_bytes))
