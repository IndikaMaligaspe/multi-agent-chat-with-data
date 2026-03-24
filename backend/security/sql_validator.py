"""
SQL validation utilities to enforce read-only database access.

All LLM-generated SQL passes through these checks before execution.
These are defence-in-depth controls; the primary protection is granting
the database user SELECT-only privileges.

Provides:
    validate_table_name()  — allowlist-style identifier check
    is_select_only()       — rejects DML/DDL statements
"""
import re
from typing import Tuple

# Statement types allowed to execute against the database
ALLOWED_STATEMENT_TYPES = frozenset(
    {"SELECT", "SHOW", "DESCRIBE", "DESC", "EXPLAIN"}
)

# Valid SQL identifier: letter or underscore, then letters/digits/underscores
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def validate_table_name(table_name: str) -> Tuple[bool, str]:
    """
    Validate a table name before interpolating it into a SQL string.

    Only allows identifiers that match the pattern ``[A-Za-z_][A-Za-z0-9_]*``.
    Rejects anything containing spaces, quotes, semicolons, or SQL keywords
    that could trigger second-order injection via the ``DESCRIBE`` command.

    Args:
        table_name: The table name supplied (possibly from LLM output).

    Returns:
        ``(True, "")`` if valid, ``(False, reason)`` if not.
    """
    if not table_name or not table_name.strip():
        return False, "Table name cannot be empty"

    cleaned = table_name.strip()

    if not _IDENTIFIER_RE.match(cleaned):
        return (
            False,
            "Invalid table name: only letters, digits, and underscores are "
            "permitted, and the name must start with a letter or underscore",
        )

    return True, ""


def is_select_only(query: str) -> Tuple[bool, str]:
    """
    Verify that a SQL query is read-only.

    Checks:
    1. First keyword belongs to ``ALLOWED_STATEMENT_TYPES``
    2. No stacked statements (semicolon mid-query after accounting for
       string literals)

    Args:
        query: Raw SQL string to validate (may be LLM-generated).

    Returns:
        ``(True, "")`` if the query is permissible,
        ``(False, reason)`` otherwise.
    """
    if not query or not query.strip():
        return False, "Query cannot be empty"

    stripped = query.strip()
    tokens = stripped.split()
    if not tokens:
        return False, "Query contains no tokens"

    first_keyword = tokens[0].upper()

    if first_keyword not in ALLOWED_STATEMENT_TYPES:
        return (
            False,
            f"Only read-only queries are permitted "
            f"(received statement type: '{first_keyword}')",
        )

    # Check for stacked statements by stripping string literals first
    # to avoid semicolons inside quoted values raising false positives.
    scrubbed = re.sub(r"'[^']*'", "''", query)
    scrubbed = re.sub(r'"[^"]*"', '""', scrubbed)

    # Remove any trailing semicolon (harmless) then check for internal ones
    remaining = scrubbed.rstrip().rstrip(";")
    if ";" in remaining:
        return False, "Multiple statements in a single query are not permitted"

    return True, ""
