"""Timetable state and workload helpers."""

from __future__ import annotations

from copy import deepcopy

from utils.helpers import DAYS, PERIODS_PER_DAY, cell_has_class, normalize_name


class TimetableManager:
    """Read-only timetable facade with daily workload calculations."""

    def __init__(self, timetables: dict[str, dict[str, list[str]]]) -> None:
        self.timetables = self._normalize_timetables(timetables)

    @property
    def teachers(self) -> list[str]:
        return sorted(self.timetables)

    def get_teacher_timetable(self, teacher: str) -> dict[str, list[str]]:
        return deepcopy(self.timetables.get(normalize_name(teacher), {}))

    def get_cell(self, teacher: str, day: str, period: int) -> str:
        periods = self.timetables.get(normalize_name(teacher), {}).get(day, [])
        if period < 1 or period > PERIODS_PER_DAY or len(periods) < period:
            return ""
        return periods[period - 1]

    def is_free(self, teacher: str, day: str, period: int) -> bool:
        return not cell_has_class(self.get_cell(teacher, day, period))

    def workload(self, teacher: str, day: str) -> int:
        periods = self.timetables.get(normalize_name(teacher), {}).get(day, [])
        return sum(1 for cell in periods if cell_has_class(cell))

    def occupied_periods(self, teacher: str, days: list[str] | None = None) -> list[tuple[str, int, str]]:
        normalized = normalize_name(teacher)
        result: list[tuple[str, int, str]] = []
        for day in days or list(DAYS):
            for period, cell in enumerate(self.timetables.get(normalized, {}).get(day, []), start=1):
                if cell_has_class(cell):
                    result.append((day, period, cell))
        return result

    @staticmethod
    def _normalize_timetables(timetables: dict[str, dict[str, list[str]]]) -> dict[str, dict[str, list[str]]]:
        normalized: dict[str, dict[str, list[str]]] = {}
        for teacher, timetable in timetables.items():
            teacher_name = normalize_name(teacher)
            normalized[teacher_name] = {}
            for day in DAYS:
                periods = list(timetable.get(day, []))[:PERIODS_PER_DAY]
                normalized[teacher_name][day] = periods + [""] * (PERIODS_PER_DAY - len(periods))
        return normalized
