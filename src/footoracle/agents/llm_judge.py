from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from footoracle.agents.prompts import judge_instruction
from footoracle.agents.roles import AgentRole
from footoracle.contracts import (
    AgentAuditRecord,
    MatchContext,
    ScorelinePrediction,
    ThreeWayProbabilities,
)
from footoracle.orchestration.council import AgentOpinion, BlackboardState, JudgeCouncilAgent


@runtime_checkable
class _SupportsAClose(Protocol):
    def aclose(self) -> Any: ...


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _normalize(home: float, draw: float, away: float) -> ThreeWayProbabilities:
    total = max(home + draw + away, 1e-9)
    return ThreeWayProbabilities(home_win=home / total, draw=draw / total, away_win=away / total)


class JudgeAdjustment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    should_correct: bool = False
    home_delta: float = Field(default=0.0, ge=-0.35, le=0.35)
    draw_delta: float = Field(default=0.0, ge=-0.35, le=0.35)
    away_delta: float = Field(default=0.0, ge=-0.35, le=0.35)
    confidence_delta: float = Field(default=0.0, ge=-0.35, le=0.35)
    rationale: list[str] = Field(default_factory=list, max_length=4)


class LlmJudgeProvider(Protocol):
    async def get_adjustment(
        self,
        judge_role: AgentRole,
        target_role: AgentRole,
        context: MatchContext,
        opinion: AgentOpinion,
    ) -> JudgeAdjustment:
        ...


def _ensure_local_base_url(base_url: str, local_only: bool) -> None:
    if not local_only:
        return

    parsed = urlparse(base_url)
    hostname = (parsed.hostname or "").strip().lower()
    if hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError(
            f"Base URL no local detectada ({base_url}). "
            "Con llm_local_only=true solo se permiten localhost/127.0.0.1/::1."
        )


def _build_messages(
    judge_role: AgentRole,
    target_role: AgentRole,
    context: MatchContext,
    opinion: AgentOpinion,
) -> list[dict[str, str]]:
    p = opinion.one_x_two
    user_prompt = (
        f"Juez: {judge_role.value}.\n"
        f"Especialidad del juez: {judge_instruction(judge_role)}\n"
        f"Opinión objetivo de rol: {target_role.value}.\n"
        f"Partido: {context.home_team} vs {context.away_team}, "
        f"competición {context.competition}, temporada {context.season}.\n"
        f"Probabilidades actuales: home={p.home_win:.3f}, draw={p.draw:.3f}, "
        f"away={p.away_win:.3f}.\n"
        f"Confianza actual: {opinion.confidence:.3f}.\n"
        "Devuelve JSON con should_correct y ajustes pequeños (deltas), sin texto adicional."
    )

    return [
        {
            "role": "system",
            "content": (
                "Eres un juez crítico de un comité de predicción. "
                "Debes detectar incoherencias y aplicar correcciones conservadoras. "
                "Responde solo con JSON válido: "
                "should_correct, home_delta, draw_delta, away_delta, "
                "confidence_delta, rationale."
            ),
        },
        {
            "role": "user",
            "content": user_prompt,
        },
    ]


def _load_json_object(raw_content: str) -> dict[str, Any]:
    text = raw_content.strip()
    if not text:
        return {}

    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidate = text[start : end + 1]
        payload = json.loads(candidate)
        if isinstance(payload, dict):
            return payload

    raise ValueError("No se pudo parsear objeto JSON desde la respuesta LLM del juez.")


def _unique(values: Iterable[str]) -> Iterable[str]:
    seen: set[str] = set()
    for value in values:
        candidate = value.strip()
        if candidate and candidate not in seen:
            seen.add(candidate)
            yield candidate


def _bound_adjustment(adjustment: JudgeAdjustment, max_adjustment: float) -> JudgeAdjustment:
    return adjustment.model_copy(
        update={
            "home_delta": _clamp(adjustment.home_delta, -max_adjustment, max_adjustment),
            "draw_delta": _clamp(adjustment.draw_delta, -max_adjustment, max_adjustment),
            "away_delta": _clamp(adjustment.away_delta, -max_adjustment, max_adjustment),
            "confidence_delta": _clamp(
                adjustment.confidence_delta,
                -max_adjustment,
                max_adjustment,
            ),
            "rationale": list(_unique(adjustment.rationale))[:4],
        }
    )


class OllamaJudgeProvider:
    def __init__(
        self,
        *,
        model_name: str,
        base_url: str,
        timeout_seconds: float,
        temperature: float,
        max_adjustment: float,
        local_only: bool,
    ) -> None:
        _ensure_local_base_url(base_url, local_only)
        self._model_name = model_name
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._temperature = temperature
        self._max_adjustment = max_adjustment
        self._client: httpx.AsyncClient | None = None
        self._client_lock = asyncio.Lock()

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client

        async with self._client_lock:
            if self._client is None:
                self._client = httpx.AsyncClient(
                    base_url=self._base_url,
                    timeout=self._timeout_seconds,
                    limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
                    http2=True,
                )
            return self._client

    async def aclose(self) -> None:
        if self._client is None:
            return
        await self._client.aclose()
        self._client = None

    async def get_adjustment(
        self,
        judge_role: AgentRole,
        target_role: AgentRole,
        context: MatchContext,
        opinion: AgentOpinion,
    ) -> JudgeAdjustment:
        payload = {
            "model": self._model_name,
            "stream": False,
            "format": "json",
            "messages": _build_messages(judge_role, target_role, context, opinion),
            "options": {
                "temperature": self._temperature,
            },
        }

        data = await self._post_json("/api/chat", payload)
        message = data.get("message", {})
        content = str(message.get("content") or "{}")

        parsed = JudgeAdjustment.model_validate(_load_json_object(content))
        return _bound_adjustment(parsed, self._max_adjustment)

    async def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        client = await self._get_client()

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.25, min=0.25, max=1.5),
            retry=retry_if_exception_type((httpx.HTTPError, ValueError)),
            reraise=True,
        ):
            with attempt:
                response = await client.post(path, json=payload)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Respuesta de Ollama juez no válida.")
                return data

        raise RuntimeError("No se pudo obtener ajuste de Ollama para juez.")


class LocalOpenAICompatibleJudgeProvider:
    def __init__(
        self,
        *,
        model_name: str,
        base_url: str,
        api_key: str,
        timeout_seconds: float,
        temperature: float,
        max_adjustment: float,
        local_only: bool,
    ) -> None:
        _ensure_local_base_url(base_url, local_only)
        self._model_name = model_name
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._temperature = temperature
        self._max_adjustment = max_adjustment
        self._client: httpx.AsyncClient | None = None
        self._client_lock = asyncio.Lock()

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client

        async with self._client_lock:
            if self._client is None:
                self._client = httpx.AsyncClient(
                    base_url=self._base_url,
                    timeout=self._timeout_seconds,
                    limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
                    http2=True,
                )
            return self._client

    async def aclose(self) -> None:
        if self._client is None:
            return
        await self._client.aclose()
        self._client = None

    async def get_adjustment(
        self,
        judge_role: AgentRole,
        target_role: AgentRole,
        context: MatchContext,
        opinion: AgentOpinion,
    ) -> JudgeAdjustment:
        payload = {
            "model": self._model_name,
            "temperature": self._temperature,
            "response_format": {"type": "json_object"},
            "messages": _build_messages(judge_role, target_role, context, opinion),
        }

        data = await self._post_json("/chat/completions", payload)
        choices = data.get("choices", [])
        if not isinstance(choices, list) or not choices:
            raise ValueError("Respuesta OpenAI-compatible juez sin choices.")

        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise ValueError("Choice inválido en respuesta OpenAI-compatible juez.")

        message = first_choice.get("message", {})
        if not isinstance(message, dict):
            raise ValueError("Message inválido en respuesta OpenAI-compatible juez.")

        content = str(message.get("content") or "{}")
        parsed = JudgeAdjustment.model_validate(_load_json_object(content))
        return _bound_adjustment(parsed, self._max_adjustment)

    async def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        client = await self._get_client()

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=0.25, min=0.25, max=1.5),
            retry=retry_if_exception_type((httpx.HTTPError, ValueError)),
            reraise=True,
        ):
            with attempt:
                response = await client.post(path, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Respuesta OpenAI-compatible juez no válida.")
                return data

        raise RuntimeError("No se pudo obtener ajuste OpenAI-compatible local para juez.")


class LlmCommitteeJudge(JudgeCouncilAgent):
    def __init__(
        self,
        judge_role: AgentRole,
        judge_provider: LlmJudgeProvider,
    ) -> None:
        self._judge_role = judge_role
        self._judge_provider = judge_provider

    async def aclose(self) -> None:
        await _maybe_aclose(self._judge_provider)

    async def evaluate(
        self,
        context: MatchContext,
        state: BlackboardState,
    ) -> BlackboardState:
        updated: dict[AgentRole, AgentOpinion] = {}
        audits = list(state.audits)

        for role, opinion in state.opinions.items():
            normalized = self._normalize_contract(opinion)

            try:
                adjustment = await self._judge_provider.get_adjustment(
                    self._judge_role,
                    role,
                    context,
                    normalized,
                )
            except Exception:
                updated[role] = normalized
                continue

            corrected = adjustment.should_correct and self._has_material_adjustment(adjustment)
            if corrected:
                adjusted_opinion = self._apply_adjustment(normalized, adjustment)
                updated[role] = adjusted_opinion
                reason = (
                    ", ".join(adjustment.rationale)
                    if adjustment.rationale
                    else "judge_adjustment"
                )
                audits.append(
                    AgentAuditRecord(
                        role=role.value,
                        backup_role=self._judge_role.value,
                        confidence=adjusted_opinion.confidence,
                        corrected=True,
                        correction_reason=reason,
                    )
                )
            else:
                updated[role] = normalized

        return BlackboardState(opinions=updated, audits=audits)

    def _has_material_adjustment(self, adjustment: JudgeAdjustment) -> bool:
        return any(
            abs(value) >= 1e-3
            for value in (
                adjustment.home_delta,
                adjustment.draw_delta,
                adjustment.away_delta,
                adjustment.confidence_delta,
            )
        )

    def _normalize_contract(self, opinion: AgentOpinion) -> AgentOpinion:
        one_x_two = _normalize(
            opinion.one_x_two.home_win,
            opinion.one_x_two.draw,
            opinion.one_x_two.away_win,
        )

        home_projection = opinion.home_projection
        away_projection = opinion.away_projection

        if home_projection.shots_on_target > home_projection.shots_total:
            home_projection = home_projection.model_copy(
                update={"shots_on_target": home_projection.shots_total}
            )

        if away_projection.shots_on_target > away_projection.shots_total:
            away_projection = away_projection.model_copy(
                update={"shots_on_target": away_projection.shots_total}
            )

        return opinion.model_copy(
            update={
                "one_x_two": one_x_two,
                "home_projection": home_projection,
                "away_projection": away_projection,
            }
        )

    def _apply_adjustment(self, opinion: AgentOpinion, adjustment: JudgeAdjustment) -> AgentOpinion:
        one_x_two = _normalize(
            _clamp(opinion.one_x_two.home_win + adjustment.home_delta, 0.02, 0.96),
            _clamp(opinion.one_x_two.draw + adjustment.draw_delta, 0.02, 0.96),
            _clamp(opinion.one_x_two.away_win + adjustment.away_delta, 0.02, 0.96),
        )

        confidence = _clamp(opinion.confidence + adjustment.confidence_delta, 0.35, 0.99)

        base_balance = opinion.one_x_two.home_win - opinion.one_x_two.away_win
        next_balance = one_x_two.home_win - one_x_two.away_win
        delta_balance = next_balance - base_balance

        home_xg = _clamp(opinion.home_projection.expected_goals + delta_balance * 0.8, 0.0, 8.0)
        away_xg = _clamp(opinion.away_projection.expected_goals - delta_balance * 0.8, 0.0, 8.0)

        rationale = list(opinion.rationale)
        for note in adjustment.rationale:
            tagged = f"{self._judge_role.value}: {note.strip()}"
            if tagged not in rationale and len(rationale) < 8:
                rationale.append(tagged)

        updated = opinion.model_copy(
            update={
                "one_x_two": one_x_two,
                "confidence": confidence,
                "rationale": rationale,
                "scoreline": ScorelinePrediction(
                    home_goals=round(home_xg),
                    away_goals=round(away_xg),
                ),
                "home_projection": opinion.home_projection.model_copy(
                    update={
                        "expected_goals": home_xg,
                        "expected_goals_against": away_xg,
                    }
                ),
                "away_projection": opinion.away_projection.model_copy(
                    update={
                        "expected_goals": away_xg,
                        "expected_goals_against": home_xg,
                    }
                ),
            }
        )

        return self._normalize_contract(updated)


async def _maybe_aclose(resource: object) -> None:
    if not isinstance(resource, _SupportsAClose):
        return

    result = resource.aclose()
    if asyncio.iscoroutine(result):
        await result
