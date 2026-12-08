"""Hook de Claude Code: formatea y revisa con ruff cada .py editado.

Se ejecuta como ``PostToolUse`` tras ``Edit``/``Write``/``MultiEdit`` (ver
``.claude/settings.json``). Claude Code le pasa por la entrada estandar un JSON
con la herramienta usada y la ruta del fichero.

Comportamiento:
    1. Si el fichero no es ``.py`` (o no existe), no hace nada.
    2. ``ruff format`` lo deja con el formato del proyecto (pyproject.toml).
    3. ``ruff check --fix`` corrige lo que es seguro corregir solo.
    4. Si quedan errores, sale con codigo 2: Claude Code le ensena a Claude
       la salida de ruff para que los arregle antes de seguir.

Usa el ruff del entorno virtual ``.venv`` si existe (Windows o Linux/Mac);
si no, el que haya en el PATH. Si no encuentra ruff, avisa pero no bloquea.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def buscar_ruff(raiz: Path) -> list[str] | None:
    """Devuelve el comando para lanzar ruff, priorizando el de ``.venv``.

    Args:
        raiz: Carpeta raiz del proyecto.

    Returns:
        Lista con el ejecutable (y argumentos fijos), o None si no hay ruff.
    """
    for candidato in (raiz / ".venv" / "Scripts" / "ruff.exe", raiz / ".venv" / "bin" / "ruff"):
        if candidato.exists():
            return [str(candidato)]
    en_path = shutil.which("ruff")
    return [en_path] if en_path else None


def main() -> int:
    """Lee el evento del hook, ejecuta ruff y devuelve el codigo de salida.

    Returns:
        0 si todo esta bien o no aplica; 2 si quedan errores de ruff.
    """
    try:
        evento = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    ruta = evento.get("tool_input", {}).get("file_path", "")
    if not ruta.endswith(".py") or not Path(ruta).exists():
        return 0

    raiz = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
    ruff = buscar_ruff(raiz)
    if ruff is None:
        print("Hook ruff: no se encuentra ruff (pip install -r requirements.txt).", file=sys.stderr)
        return 0

    subprocess.run([*ruff, "format", "--quiet", ruta], cwd=raiz, check=False)
    revision = subprocess.run(
        [*ruff, "check", "--fix", "--quiet", ruta],
        cwd=raiz,
        capture_output=True,
        text=True,
        check=False,
    )
    if revision.returncode != 0:
        print(f"ruff check encontro problemas en {ruta}:", file=sys.stderr)
        print(revision.stdout or revision.stderr, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
