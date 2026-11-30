"""Live backend targets used by the Streamlit integration adapters."""
from .base import Target

# Real package bridges included in this repository.
MEMBER1_EXTRACT = Target(
    module="data_ingestion1.streamlit_adapter", function="extract_records", timeout=600
)

# Member 2 retrieval/Q&A code is not included in this ZIP.
MEMBER2_INDEX = Target(module=None, function=None, timeout=600)
MEMBER2_ANSWER = Target(module=None, function=None, timeout=90)

MEMBER3_COMPARE = Target(
    module="integration.member3_backend", function="compare_records", timeout=600
)
