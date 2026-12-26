"""Small, dependency-free gateway policy helpers."""
import hmac
import os
import re
from pathlib import Path
from uuid import UUID

WORKFLOWS = {
    "bootstrap": "bootstrap-catalog",
    "discover": "discover-repositories",
    "investigate": "investigate-ticket",
    "analyze-pr": "analyze-pr",
    "consolidate": "consolidate-memory",
    "refresh": "refresh-knowledge",
}
TEMPLATES = {"repository", "ticket", "pr", "finding", "run", "inventory"}
OUTCOMES = {"complete", "partial", "blocked", "failed", "no_new_knowledge"}

def validate_token(token: bytes) -> bytes:
    if not re.fullmatch(rb"[0-9a-fA-F]{64}", token):
        raise ValueError("MCP token must be 64 hexadecimal characters")
    return token

def load_token(path: str) -> bytes:
    try:
        token = Path(path).read_bytes().strip()
    except OSError:
        raise ValueError("Cannot read KB_TOKEN_FILE") from None
    return validate_token(token)

def load_configured_token() -> bytes:
    """Use nonempty KB_TOKEN first; otherwise read KB_TOKEN_FILE. Fail closed."""
    value = os.environ.get("KB_TOKEN", "")
    if value:
        try:
            token = value.encode("ascii")
        except UnicodeEncodeError:
            raise ValueError("MCP token must be 64 hexadecimal characters") from None
        return validate_token(token)
    path = os.environ.get("KB_TOKEN_FILE", "")
    if path:
        return load_token(path)
    raise ValueError("Configure KB_TOKEN or KB_TOKEN_FILE")

def authorized(headers: list[tuple[bytes, bytes]], token: bytes) -> bool:
    values = [v for k, v in headers if k.lower() == b"authorization"]
    return len(values) == 1 and hmac.compare_digest(values[0], b"Bearer " + token)

def workflow_text(root: Path, name: str, include_policy: bool = True) -> str:
    if name not in WORKFLOWS:
        raise ValueError("Unknown workflow: choose " + ", ".join(WORKFLOWS))
    return ((root / "AGENTS.md").read_text() + "\n\n" if include_policy else "") + (
        root / "skills" / WORKFLOWS[name] / "SKILL.md"
    ).read_text()

def template_text(root: Path, name: str) -> str:
    if name not in TEMPLATES:
        raise ValueError("Unknown note kind")
    return (root / "templates" / (name + ".md")).read_text()

def validate_receipt(receipt: dict, expected_id: str, expected_ticket: str) -> None:
    if str(UUID(expected_id)) != expected_id or receipt.get("run_id") != expected_id:
        raise ValueError("Run ID mismatch")
    if not expected_ticket or receipt.get("ticket") != expected_ticket:
        raise ValueError("Ticket mismatch")
    if receipt.get("outcome") not in OUTCOMES:
        raise ValueError("Unknown outcome")
    if not isinstance(receipt.get("summary"), str) or not receipt["summary"].strip():
        raise ValueError("Missing summary")
    for key in ("evidence", "limitations", "finding_refs", "rejected_hypotheses"):
        values = receipt.get(key)
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise ValueError("Invalid " + key)
    if receipt["outcome"] in {"partial", "blocked", "failed"} and not receipt["limitations"]:
        raise ValueError("Missing failure/limitation")
    if receipt["outcome"] == "complete" and not receipt["evidence"]:
        raise ValueError("Complete run requires evidence")

# Explicit allowlist; unknown upstream tools are denied even when directly invoked.
ALLOWED_TOOLS = frozenset({
    "kb_get_workflow", "kb_get_template", "kb_new_run_id",
    "read_note", "search_notes", "write_note", "edit_note",
    "build_context", "list_directory", "recent_activity", "list_memory_projects",
})

def check_tool_call(name: str, arguments: dict) -> None:
    if name not in ALLOWED_TOOLS:
        raise ValueError("Tool not permitted by engineering gateway")
    if name == "edit_note" or (name == "write_note" and arguments.get("overwrite")):
        if not arguments.get("expected_checksum"):
            raise ValueError("Existing note updates require expected_checksum from a fresh JSON read")
    if name in {"write_note", "edit_note"}:
        if arguments.get("project", "main") != "main":
            raise ValueError("Writes must target main")
        if arguments.get("project_id") or arguments.get("workspace"):
            raise ValueError("Explicit project IDs or workspace routing are not permitted")
