from __future__ import annotations

from typing import Protocol, cast

import pytest

import footoracle.agents.factory as agent_factory
from footoracle.agents.factory import build_judges, build_primary_agents
from footoracle.agents.roles import AgentRole, judge_roles, primary_roles
from footoracle.settings import Settings


class _JudgeWithRole(Protocol):
    _judge_role: AgentRole


def test_primary_factory_defaults_to_mock_agents() -> None:
    settings = Settings(
        llm_primary_agents_enabled=False,
        model_provider="local-ollama",
    )

    primary_agents = build_primary_agents(settings)

    assert set(primary_agents.keys()) == set(primary_roles())
    assert all(agent.__class__.__name__ == "MockPrimaryAgent" for agent in primary_agents.values())


def test_primary_factory_falls_back_when_local_provider_builder_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_primary_agents_enabled=True,
        model_provider="local-ollama",
    )

    monkeypatch.setattr(agent_factory, "_build_local_adjustment_provider", lambda _: None)

    primary_agents = build_primary_agents(settings)

    assert all(agent.__class__.__name__ == "MockPrimaryAgent" for agent in primary_agents.values())


def test_primary_factory_builds_llm_agents_for_local_openai_compatible_provider() -> None:
    settings = Settings(
        llm_primary_agents_enabled=True,
        model_provider="local-openai-compatible",
    )

    primary_agents = build_primary_agents(settings)

    assert set(primary_agents.keys()) == set(primary_roles())
    assert all(agent.__class__.__name__ == "LlmPrimaryAgent" for agent in primary_agents.values())


def test_judges_factory_has_roles_for_all_judges() -> None:
    settings = Settings(
        llm_judge_agents_enabled=False,
        model_provider="local-ollama",
    )

    judges = build_judges(settings)

    expected_judge_roles = set(judge_roles())
    assert {cast(_JudgeWithRole, judge)._judge_role for judge in judges} == expected_judge_roles


def test_judges_factory_falls_back_to_mock_when_provider_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        llm_judge_agents_enabled=True,
        model_provider="local-ollama",
    )

    monkeypatch.setattr(agent_factory, "_build_local_judge_provider", lambda _: None)

    judges = build_judges(settings)

    assert all(judge.__class__.__name__ == "MockCommitteeJudge" for judge in judges)


def test_judges_factory_builds_llm_judges_for_local_provider() -> None:
    settings = Settings(
        llm_judge_agents_enabled=True,
        model_provider="local-openai-compatible",
    )

    judges = build_judges(settings)

    assert {cast(_JudgeWithRole, judge)._judge_role for judge in judges} == set(judge_roles())
    assert all(judge.__class__.__name__ == "LlmCommitteeJudge" for judge in judges)

