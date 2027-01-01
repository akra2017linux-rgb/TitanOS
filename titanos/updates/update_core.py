"""Protótipo 0.4: consulta somente leitura. Não instala pacotes."""
from __future__ import annotations
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class Update:
    package: str
    current: str
    available: str

@dataclass(frozen=True)
class Result:
    state: str
    updates: tuple[Update, ...] = ()
    error: str = ""

LINE = re.compile(r"^([a-zA-Z0-9@._+\-]+)\s+(\S+)\s+->\s+(\S+)$")
def interpret(exit_code: int, stdout: str, stderr: str = "") -> Result:
    if exit_code not in (0, 2):
        return Result("error", error="Não foi possível consultar as atualizações. " + stderr.strip()[:300])
    if exit_code == 2:
        if stdout.strip():
            return Result("error", error="A consulta retornou uma resposta inesperada.")
        return Result("none")
    updates = []
    for raw in stdout.splitlines():
        line = raw.strip()
        if not line:
            continue
        match = LINE.fullmatch(line)
        if not match:
            return Result("error", error="A consulta retornou uma linha em formato inesperado.")
        updates.append(Update(*match.groups()))
    return Result("available", tuple(updates)) if updates else Result("none")
