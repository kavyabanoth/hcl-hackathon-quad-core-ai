"""Adapter layer between the frontend and the other members' modules."""
from .factory import LIVE, DEMO, get_backends

__all__ = ["LIVE", "DEMO", "get_backends"]
