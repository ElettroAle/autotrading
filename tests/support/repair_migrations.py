"""Readings of the source of the Alembic migrations that repair data, for the architecture tests of their ADRs (ADR
riparazione-delle-chiusure-attribuite-a-un-altro-flusso, ADR riparazione-delle-chiusure-manuali-non-attribuite).
"""

import ast
import re
from pathlib import Path

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"
UUID_TEXT = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def migration_naming(repair_table: str) -> str:
    """The source of the only migration that names the table of its repair."""
    (source,) = [
        text for path in sorted(MIGRATIONS.glob("*.py")) if repair_table in (text := path.read_text(encoding="utf-8"))
    ]
    return source


def identifiers_written(source: str) -> list[str]:
    """The identifiers written as text in the source of a migration."""
    return UUID_TEXT.findall(source)


def downgrade_restores(source: str) -> bool:
    """Whether the downgrade of the migration does anything at all."""
    (downgrade,) = [
        node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == "downgrade"
    ]
    return not all(isinstance(statement, ast.Pass) for statement in downgrade.body)
