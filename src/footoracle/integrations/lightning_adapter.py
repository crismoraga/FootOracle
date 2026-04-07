from __future__ import annotations

import importlib
from dataclasses import dataclass
from types import ModuleType


class LightningAdapterError(RuntimeError):
    pass


@dataclass(frozen=True)
class LightningRuntimeAdapter:
    enabled: bool
    reason: str | None = None

    @classmethod
    def autodetect(cls) -> LightningRuntimeAdapter:
        try:
            importlib.import_module("agentlightning")
            return cls(enabled=True, reason=None)
        except Exception as exc:
            return cls(enabled=False, reason=str(exc))

    def require(self) -> None:
        if not self.enabled:
            raise LightningAdapterError(
                "Agent Lightning no está disponible en este entorno. "
                f"Detalle: {self.reason or 'sin detalle'}"
            )

    def load_module(self) -> ModuleType:
        self.require()
        return importlib.import_module("agentlightning")
