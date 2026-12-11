"""Store local en JSON para YouTubeSource (solo lo que la fuente usa).

YouTubeSource pide get_state/set_state (índice de queries y pageToken por query)
y winning_channels. Guardar el estado en disco permite que una segunda corrida
siga en la página siguiente en vez de repetir las mismas búsquedas (y gastar cuota).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional


class JsonStateStore:
    def __init__(self, path: Path, winning: Optional[list[str]] = None) -> None:
        self.path = Path(path)
        self._winning = list(winning or [])
        self._state: dict[str, str] = {}
        if self.path.exists():
            try:
                self._state = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._state = {}

    def get_state(self, key: str) -> Optional[str]:
        """Devuelve el valor guardado para una clave (o None)."""
        return self._state.get(key)

    def set_state(self, key: str, value: str) -> None:
        """Guarda un valor para una clave."""
        self._state[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._state, ensure_ascii=False, indent=1), encoding="utf-8")

    def winning_channels(self) -> list[str]:
        # shortcut: arranca vacío (no hay referentes previos de Andrés); subir a canales
        # ganadores cuando haya una corrida anterior que los defina.
        """Canales ganadores previos (la interfaz de la máquina lo pide). Hoy arranca vacío."""
        return list(self._winning)
