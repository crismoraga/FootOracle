# FootOracle Streamlit UI

Interfaz visual para operar FootOracle con flujo completo de:

1. Selección de competición
2. Selección de partido
3. Ejecución de predicción
4. Visualización de probabilidades, mercados, auditoría y riesgo

## Ejecución

```bash
uv run streamlit run ui/app.py
```

## Configuración opcional

- `FOOTORACLE_API_BASE_URL` (default: `http://127.0.0.1:8000`)

Ejemplo:

```bash
$env:FOOTORACLE_API_BASE_URL = "http://127.0.0.1:8000"
uv run streamlit run ui/app.py
```
