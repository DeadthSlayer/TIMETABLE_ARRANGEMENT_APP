"""Substitute assignment engine."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable, TypeAlias

from core.timetable_manager import TimetableManager
from utils.helpers import DAYS, cell_has_class, normalize_name, subjects_match

AssignmentKey: TypeAlias = tuple[str, int] | tuple[str, str, int]


@dataclass(frozen=True)
class Candidate:
    teacher: str
    subject_match: bool
    workload: int
    daily_assignments: int
    own_slot: str

    @property
    def sort_key(self) -> tuple[int, int, int, str]:
        return (0 if self.subject_match else 1, self.workload, self.daily_assignments, self.teacher)


class SubstituteScheduler:
    """Assign substitutes for one or more absent teachers."""

    def __init__(
        self,
        timetable_manager: TimetableManager,
        teacher_subjects: dict[str, list[str]],
        max_periods_per_day: int = 7,
        max_extra_assignments_per_day: int = 3,
    ) -> None:
        self.manager = timetable_manager
        self.teacher_subjects = {normalize_name(name): subjects for name, subjects in teacher_subjects.items()}
        self.max_periods_per_day = max_periods_per_day
        self.max_extra_assignments_per_day = max_extra_assignments_per_day

    def assign_substitutes(
        self,
        absent_teachers: str | Iterable[str],
        days: list[str] | None = None,
    ) -> dict[AssignmentKey, dict[str, str | None]]:
        """Assign substitutes for all occupied periods of absent teacher(s)."""
        single_teacher_request = isinstance(absent_teachers, str)
        if single_teacher_request:
            absent = {normalize_name(absent_teachers)}
        else:
            absent = {normalize_name(teacher) for teacher in absent_teachers}

        target_days = days or list(DAYS)
        results: dict[AssignmentKey, dict[str, str | None]] = {}
        booked: set[tuple[str, str, int]] = set()
        extra_load: dict[tuple[str, str], int] = defaultdict(int)

        for absent_teacher in sorted(absent):
            for day, period, subject in self.manager.occupied_periods(absent_teacher, target_days):
                assignment_key: AssignmentKey = (day, period) if single_teacher_request else (absent_teacher, day, period)
                candidate = self._best_candidate(absent, day, period, subject, booked, extra_load)

                if candidate is None:
                    results[assignment_key] = {
                        "subject": subject,
                        "absent_teacher": absent_teacher,
                        "assigned_to": None,
                        "own_slot": "",
                        "reason": "No free eligible teacher",
                    }
                    continue

                own_slot = self.manager.get_cell(candidate.teacher, day, period)
                if cell_has_class(own_slot):
                    results[assignment_key] = {
                        "subject": subject,
                        "absent_teacher": absent_teacher,
                        "assigned_to": None,
                        "own_slot": own_slot,
                        "reason": f"Blocked: {candidate.teacher} has {own_slot} in own timetable",
                    }
                    continue

                booked.add((candidate.teacher, day, period))
                extra_load[(candidate.teacher, day)] += 1
                results[assignment_key] = {
                    "subject": subject,
                    "absent_teacher": absent_teacher,
                    "assigned_to": candidate.teacher,
                    "own_slot": "FREE",
                    "reason": "subject match" if candidate.subject_match else "free teacher",
                }

        return results

    def _best_candidate(
        self,
        absent: set[str],
        day: str,
        period: int,
        subject: str,
        booked: set[tuple[str, str, int]],
        extra_load: dict[tuple[str, str], int],
    ) -> Candidate | None:
        candidates: list[Candidate] = []

        for teacher in self.manager.teachers:
            if teacher in absent:
                continue
            if (teacher, day, period) in booked:
                continue
            own_slot = self.manager.get_cell(teacher, day, period)
            if cell_has_class(own_slot):
                continue

            workload = self.manager.workload(teacher, day)
            daily_assignments = extra_load[(teacher, day)]
            if workload + daily_assignments >= self.max_periods_per_day:
                continue
            if daily_assignments >= self.max_extra_assignments_per_day:
                continue

            candidates.append(
                Candidate(
                    teacher=teacher,
                    subject_match=subjects_match(subject, self.teacher_subjects.get(teacher, [])),
                    workload=workload,
                    daily_assignments=daily_assignments,
                    own_slot=own_slot or "FREE",
                )
            )

        if not candidates:
            return None
        return sorted(candidates, key=lambda candidate: candidate.sort_key)[0]
