# Guía de Contribución: Equipo FootOracle

¡Gracias por tu interés en **FootOracle**! Como proyecto de *Nivel Enterprise*, exigimos estándares de calidad, robustez y tipado excepcionales.

Esta no es una guía de contribución genérica: aquí se documentan las reglas de ingeniería imperativas para cualquier propuesta de cambio (`Pull Request`).

---

## 🚀 1. Flujo de Trabajo (Git Flow Estricto)

1. Cierra (o asocia) un issue existente documentando la necesidad operativa, bug o métrica que quieres optimizar.
2. Crea tu rama desde `main`: `git checkout -b feature/nombre-corto-descriptivo`.
3. Haz commits pequeños y descriptivos: usa _Conventional Commits_ (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`).
4. El PR debe incluir una justificación de la arquitectura y la evidencia de haber pasado los *Quality Gates*.

---

## 💻 2. Quality Gates y Validación Local

No revisaremos PRs que no pasen al 100% nuestras pipelines. Antes de hacer `git push`, ejecuta:

```bash
# 1. Chequeo de Lint y Estilo
uv run ruff check src tests

# 2. Análisis estático de tipos (Strict Mode)
uv run mypy src

# 3. Tests automatizados
uv run pytest
```

---

## 🧠 3. Principios de Código (Python Experto)

Aplica el comportamiento **Principal Engineer**:

- **Tipado Estricto (Obligatorio):** Todo parámetro y retorno debe tener Type Hints (sintaxis 3.10+). No uses diccionarios mágicos sin tipar; emplea `pydantic.BaseModel` o `dataclasses`.
- **Estructuras Defensivas:** Todos los modelos Pydantic deben usar `model_config = ConfigDict(extra="forbid")`. Se bloquea de raíz todo payload ambiguo.
- **Fail-Safe y Manejo de Errores:** Nunca silencies excepciones (`except Exception: pass`). Atrapa errores concretos y usa el sistema de telemetría/estructurado de `footoracle.errors`.
- **Inmutabilidad y Funciones Puras:** Desacopla la lógica de negocio temporal de los side-effects (red, llamadas API).
- **Rendimiento Pobre = PR Rechazado:** Evita loops `for` con búsquedas O(N^2). Usa iteradores, generadores y operaciones vectoriales o set/dictionaries (`O(1)`).

---

## 📉 4. Arquitectura y "Council Multiagente"

Si vas a agregar o modificar un componente predictivo, recuerda:
- Tu código debe soportar fallback a proveedores sintéticos (`mock`).
- Las modificaciones en `MatchContext` y `PredictionOutput` se debatirán extensamente ya que modelan el _domain boundary_ global.
- Los agentes LLM **nunca** son indispensables para la resiliencia operativa; el orquestador garantiza una salida mediante los `backup_agents` determinísticos.

---

## 🤝 5. Estilo de los PRs (Pull Requests)

Incluye en la descripción de tu PR:
1. **Scope:** ¿Qué estás implementando/reparando?
2. **Arquitectura:** ¿Por qué escogiste este enfoque?
3. **Métricas en Backtesting (opcional pero deseable):** Si cambias el `risk engine` o la `calibración`, adjunta un pantallazo de cómo ha mejorado la métrica Brier, Log-Loss o ECE del `/v1/evaluation/backtest`.

¡Gracias por ayudarnos a mantener la excelencia elitista de FootOracle! ⚽🔮
