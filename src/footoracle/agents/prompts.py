from __future__ import annotations

from footoracle.agents.roles import AgentRole

_ROLE_INSTRUCTIONS: dict[AgentRole, str] = {
    AgentRole.TACTICAL_PRIMARY: (
        "Evalúa emparejamientos tácticos, presión, ritmo, transición y superioridades posicionales."
    ),
    AgentRole.FORM_PRIMARY: (
        "Prioriza forma reciente, tendencia de rendimiento y consistencia competitiva."
    ),
    AgentRole.INJURY_PRIMARY: (
        "Analiza impacto de lesiones/sanciones en estructura y rendimiento esperado."
    ),
    AgentRole.CONTEXT_PRIMARY: (
        "Incluye contexto de calendario, fatiga, localía y relevancia competitiva."
    ),
    AgentRole.H2H_PRIMARY: (
        "Usa histórico entre equipos sin sobreajustar muestras pequeñas."
    ),
    AgentRole.PSYCHOLOGY_PRIMARY: (
        "Analiza el aspecto psicológico, presión mediática, dinámicas de vestuario y motivación."
    ),
    AgentRole.WEATHER_PRIMARY: (
        "Evalúa condiciones climáticas, estado del campo, viento, lluvia y su impacto en el juego."
    ),
    AgentRole.REFEREE_PRIMARY: (
        "Considera el historial del árbitro, tendencia a sacar tarjetas, "
        "faltas permitidas y estilo de arbitraje."
    ),
}

_JUDGE_INSTRUCTIONS: dict[AgentRole, str] = {
    AgentRole.COMMITTEE_JUDGE_A: (
        "Evalúa coherencia probabilística, consistencia entre scoreline y xG, "
        "y robustez de la confianza reportada."
    ),
    AgentRole.COMMITTEE_JUDGE_B: (
        "Evalúa contradicciones causales entre señales tácticas/contextuales, "
        "y corrige sesgos excesivos o sobreajustes."
    ),
}

def role_instruction(role: AgentRole) -> str:
    return _ROLE_INSTRUCTIONS.get(
        role,
        "Ajusta probabilidades con prudencia y justificación basada en señales verificables.",
    )


def judge_instruction(role: AgentRole) -> str:
    return _JUDGE_INSTRUCTIONS.get(
        role,
        "Actúa como juez crítico y aplica correcciones conservadoras con trazabilidad.",
    )
