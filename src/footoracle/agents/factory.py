from __future__ import annotations

import logging

from footoracle.agents.llm_judge import (
    LlmCommitteeJudge,
    LlmJudgeProvider,
    LocalOpenAICompatibleJudgeProvider,
    OllamaJudgeProvider,
)
from footoracle.agents.llm_primary import (
    LlmAdjustmentProvider,
    LlmPrimaryAgent,
    LocalOpenAICompatibleAdjustmentProvider,
    OllamaAdjustmentProvider,
)
from footoracle.agents.roles import AgentRole, judge_roles, primary_roles
from footoracle.orchestration.council import (
    JudgeCouncilAgent,
    MockCommitteeJudge,
    MockPrimaryAgent,
    PrimaryCouncilAgent,
)
from footoracle.settings import Settings

logger = logging.getLogger(__name__)


def build_primary_agents(settings: Settings) -> dict[AgentRole, PrimaryCouncilAgent]:
    if not settings.llm_primary_agents_enabled:
        return {role: MockPrimaryAgent(role) for role in primary_roles()}

    provider = _build_local_adjustment_provider(settings)
    if provider is None:
        logger.warning(
            "LLM primarios habilitados pero provider '%s' no construible; se aplica fallback mock.",
            settings.model_provider,
        )
        return {role: MockPrimaryAgent(role) for role in primary_roles()}

    return {
        role: LlmPrimaryAgent(
            role=role,
            adjustment_provider=provider,
        )
        for role in primary_roles()
    }


def _build_local_adjustment_provider(settings: Settings) -> LlmAdjustmentProvider | None:
    if settings.model_provider == "local-ollama":
        return OllamaAdjustmentProvider(
            model_name=settings.model_name,
            base_url=settings.ollama_base_url,
            timeout_seconds=settings.llm_request_timeout_seconds,
            temperature=settings.llm_temperature,
            max_adjustment=settings.llm_max_adjustment,
            local_only=settings.llm_local_only,
        )

    if settings.model_provider == "local-openai-compatible":
        return LocalOpenAICompatibleAdjustmentProvider(
            model_name=settings.model_name,
            base_url=settings.local_openai_compat_base_url,
            api_key=settings.local_openai_compat_api_key.get_secret_value(),
            timeout_seconds=settings.llm_request_timeout_seconds,
            temperature=settings.llm_temperature,
            max_adjustment=settings.llm_max_adjustment,
            local_only=settings.llm_local_only,
        )

    return None


def _build_local_judge_provider(settings: Settings) -> LlmJudgeProvider | None:
    if settings.model_provider == "local-ollama":
        return OllamaJudgeProvider(
            model_name=settings.model_name,
            base_url=settings.ollama_base_url,
            timeout_seconds=settings.llm_request_timeout_seconds,
            temperature=settings.llm_temperature,
            max_adjustment=settings.llm_judge_max_adjustment,
            local_only=settings.llm_local_only,
        )

    if settings.model_provider == "local-openai-compatible":
        return LocalOpenAICompatibleJudgeProvider(
            model_name=settings.model_name,
            base_url=settings.local_openai_compat_base_url,
            api_key=settings.local_openai_compat_api_key.get_secret_value(),
            timeout_seconds=settings.llm_request_timeout_seconds,
            temperature=settings.llm_temperature,
            max_adjustment=settings.llm_judge_max_adjustment,
            local_only=settings.llm_local_only,
        )

    return None


def build_judges(settings: Settings) -> list[JudgeCouncilAgent]:
    if not settings.llm_judge_agents_enabled:
        return [MockCommitteeJudge(role) for role in judge_roles()]

    provider = _build_local_judge_provider(settings)
    if provider is None:
        logger.warning(
            "LLM jueces habilitados pero provider '%s' no construible; se aplica fallback mock.",
            settings.model_provider,
        )
        return [MockCommitteeJudge(role) for role in judge_roles()]

    return [LlmCommitteeJudge(judge_role=role, judge_provider=provider) for role in judge_roles()]


def build_mock_judges() -> list[JudgeCouncilAgent]:
    return [MockCommitteeJudge(role) for role in judge_roles()]
