from __future__ import annotations

from enum import StrEnum


class AgentRole(StrEnum):
    TACTICAL_PRIMARY = "tactical_primary"
    FORM_PRIMARY = "form_primary"
    INJURY_PRIMARY = "injury_primary"
    CONTEXT_PRIMARY = "context_primary"
    H2H_PRIMARY = "h2h_primary"
    PSYCHOLOGY_PRIMARY = "psychology_primary"
    WEATHER_PRIMARY = "weather_primary"
    REFEREE_PRIMARY = "referee_primary"

    COMMITTEE_JUDGE_A = "committee_judge_a"
    COMMITTEE_JUDGE_B = "committee_judge_b"


def primary_roles() -> tuple[AgentRole, ...]:
    return (
        AgentRole.TACTICAL_PRIMARY,
        AgentRole.FORM_PRIMARY,
        AgentRole.INJURY_PRIMARY,
        AgentRole.CONTEXT_PRIMARY,
        AgentRole.H2H_PRIMARY,
        AgentRole.PSYCHOLOGY_PRIMARY,
        AgentRole.WEATHER_PRIMARY,
        AgentRole.REFEREE_PRIMARY,
    )

def judge_roles() -> tuple[AgentRole, ...]:
    return (
        AgentRole.COMMITTEE_JUDGE_A,
        AgentRole.COMMITTEE_JUDGE_B,
    )
