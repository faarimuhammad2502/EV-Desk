"""Borrow Mode untuk EV Desk: penegakan di ruang user, tanpa registry & tanpa admin."""

from .engine import BorrowEngine, BorrowError, get_engine

__all__ = ["BorrowEngine", "BorrowError", "get_engine"]
