from __future__ import annotations

import os
from contextlib import suppress
from datetime import datetime
from typing import Any

import httpx
import streamlit as st


def _normalize_base_url(raw_url: str) -> str:
    cleaned = raw_url.strip().rstrip("/")
    if not cleaned:
        return "http://127.0.0.1:8000"
    return cleaned


@st.cache_data(ttl=600, show_spinner=False)
def _fetch_competitions(api_base_url: str) -> list[dict[str, Any]]:
    url = f"{api_base_url}/v1/competitions"
    with httpx.Client(timeout=8.0) as client:
        response = client.get(url)
        response.raise_for_status()
        payload = response.json()
    if not isinstance(payload, list):
        raise ValueError("Respuesta inválida de /v1/competitions")
    return payload


@st.cache_data(ttl=300, show_spinner=False)
def _fetch_fixtures(api_base_url: str, competition_id: int) -> list[dict[str, Any]]:
    url = f"{api_base_url}/v1/competitions/{competition_id}/matches"
    with httpx.Client(timeout=8.0) as client:
        response = client.get(url)
        response.raise_for_status()
        payload = response.json()
    if not isinstance(payload, list):
        raise ValueError("Respuesta inválida de /matches")
    return payload


def _request_prediction(api_base_url: str, fixture: dict[str, Any]) -> dict[str, Any]:
    kickoff = str(fixture.get("kickoff_utc", ""))
    competition = str(st.session_state.get("selected_competition_name", "Unknown"))
    season = str(st.session_state.get("selected_competition_season", "2025/2026"))

    payload = {
        "context": {
            "match_id": str(fixture.get("match_id", "")),
            "competition": competition,
            "season": season,
            "kickoff_utc": kickoff,
            "home_team": str(fixture.get("home_team", "")),
            "away_team": str(fixture.get("away_team", "")),
        }
    }

    with httpx.Client(timeout=20.0) as client:
        response = client.post(f"{api_base_url}/v1/predictions", json=payload)
        response.raise_for_status()
        result = response.json()

    if not isinstance(result, dict):
        raise ValueError("Respuesta inválida de /v1/predictions")
    return result


def _render_prediction(prediction: dict[str, Any]) -> None:
    st.subheader("Veredicto del Council")

    one_x_two = prediction.get("one_x_two", {})
    col1, col2, col3 = st.columns(3)
    col1.metric("Home Win", f"{float(one_x_two.get('home_win', 0.0)):.1%}")
    col2.metric("Draw", f"{float(one_x_two.get('draw', 0.0)):.1%}")
    col3.metric("Away Win", f"{float(one_x_two.get('away_win', 0.0)):.1%}")

    confidence = float(prediction.get("confidence", 0.0))
    uncertainty = float(prediction.get("risk", {}).get("uncertainty_score", 0.0))

    st.progress(min(max(confidence, 0.0), 1.0), text=f"Confianza global: {confidence:.1%}")
    st.caption(f"Incertidumbre estimada: {uncertainty:.1%}")

    markets = prediction.get("markets", {})
    st.markdown("### Mercados")
    market_cols = st.columns(4)
    market_cols[0].metric("Over 2.5", f"{float(markets.get('over_2_5_goals', 0.0)):.1%}")
    market_cols[1].metric("BTTS", f"{float(markets.get('both_teams_to_score', 0.0)):.1%}")
    market_cols[2].metric("CS Home", f"{float(markets.get('clean_sheet_home', 0.0)):.1%}")
    market_cols[3].metric("CS Away", f"{float(markets.get('clean_sheet_away', 0.0)):.1%}")

    scoreline = prediction.get("scoreline", {})
    st.markdown(
        f"### Marcador estimado: **{int(scoreline.get('home_goals', 0))} - "
        f"{int(scoreline.get('away_goals', 0))}**"
    )

    rationale = prediction.get("rationale", [])
    st.markdown("### Razonamiento")
    if isinstance(rationale, list) and rationale:
        for idx, note in enumerate(rationale, start=1):
            st.write(f"{idx}. {note}")
    else:
        st.info("Sin racionales disponibles para esta predicción.")

    with st.expander("Auditoría de agentes y jueces"):
        st.json(prediction.get("audit", []))

    with st.expander("Diagnósticos y riesgo"):
        st.json(
            {
                "diagnostics": prediction.get("diagnostics", {}),
                "risk": prediction.get("risk", {}),
                "evidence": prediction.get("evidence", {}),
                "model_version": prediction.get("model_version"),
                "data_provider": prediction.get("data_provider"),
                "generated_at": prediction.get("generated_at"),
            }
        )


def main() -> None:
    st.set_page_config(
        page_title="FootOracle War Room",
        page_icon="⚽",
        layout="wide",
    )

    st.title("⚽ FootOracle — War Room")
    st.caption("Interfaz profesional para comité multiagente + jueces LLM.")

    default_base_url = os.getenv("FOOTORACLE_API_BASE_URL", "http://127.0.0.1:8000")

    with st.sidebar:
        st.header("Configuración")
        api_base_url = _normalize_base_url(
            st.text_input("API Base URL", value=default_base_url)
        )

        if st.button("Verificar salud API", use_container_width=True):
            try:
                with httpx.Client(timeout=5.0) as client:
                    response = client.get(f"{api_base_url}/health")
                    response.raise_for_status()
                    health = response.json()
                st.success("API online")
                st.json(health)
            except Exception as exc:
                st.error(f"No se pudo conectar con la API: {exc}")

    try:
        competitions = _fetch_competitions(api_base_url)
    except Exception as exc:
        st.error(f"Error cargando competiciones: {exc}")
        st.stop()

    if not competitions:
        st.warning("No hay competiciones disponibles en este momento.")
        st.stop()

    competition_options = {
        f"{c.get('country', 'N/A')} · {c.get('name', 'Unknown')} ({c.get('season', '-')})": c
        for c in competitions
    }
    selected_label = st.selectbox("Competición", options=list(competition_options.keys()))
    selected_competition = competition_options[selected_label]

    st.session_state["selected_competition_name"] = str(selected_competition.get("name", "Unknown"))
    st.session_state["selected_competition_season"] = str(
        selected_competition.get("season", "2025/2026")
    )

    competition_id = int(selected_competition.get("id", 0))
    if competition_id <= 0:
        st.error("Competition ID inválido.")
        st.stop()

    try:
        fixtures = _fetch_fixtures(api_base_url, competition_id)
    except Exception as exc:
        st.error(f"Error cargando fixtures: {exc}")
        st.stop()

    if not fixtures:
        st.info("No se encontraron partidos próximos para esta competición.")
        st.stop()

    fixture_options = {}
    for fixture in fixtures:
        kickoff_raw = str(fixture.get("kickoff_utc", ""))
        kickoff_label = kickoff_raw
        with suppress(ValueError):
            kickoff_label = datetime.fromisoformat(kickoff_raw.replace("Z", "+00:00")).strftime(
                "%Y-%m-%d %H:%M UTC"
            )

        label = (
            f"{fixture.get('home_team', 'Home')} vs {fixture.get('away_team', 'Away')} "
            f"· {kickoff_label}"
        )
        fixture_options[label] = fixture

    selected_fixture_label = st.selectbox("Partido", options=list(fixture_options.keys()))
    selected_fixture = fixture_options[selected_fixture_label]

    st.markdown("---")

    if st.button("Ejecutar Predicción", type="primary", use_container_width=True):
        try:
            with st.status("Ejecutando consejo multiagente", expanded=True) as status:
                st.write("Cargando contexto y evidencia...")
                st.write("Ejecutando agentes primarios...")
                st.write("Aplicando comité de jueces...")
                prediction = _request_prediction(api_base_url, selected_fixture)
                status.update(label="Predicción completada", state="complete")

            _render_prediction(prediction)
        except Exception as exc:
            st.error(f"No se pudo obtener predicción: {exc}")


if __name__ == "__main__":
    main()
