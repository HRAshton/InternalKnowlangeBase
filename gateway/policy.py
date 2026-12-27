"""Small, dependency-free gateway policy helpers."""
import hmac
import os
import re
from pathlib import Path
from uuid import UUID
from .packs import engineering_pack

# Compatibility for offline callers; runtime workflows are pack-defined.
WORKFLOWS = engineering_pack().workflow_files
TEMPLATES = set(engineering_pack().template_files)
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

def load_configured_token(variable="KB_TOKEN") -> bytes:
    """Use nonempty runtime token first, otherwise its mounted file."""
    value = os.environ.get(variable, "")
    if value:
        try:
            token = value.encode("ascii")
        except UnicodeEncodeError:
            raise ValueError("MCP token must be 64 hexadecimal characters") from None
        return validate_token(token)
    path = os.environ.get(variable+"_FILE", "")
    if path:
        return load_token(path)
    raise ValueError("Configure "+variable+" or "+variable+"_FILE")

def authorized(headers: list[tuple[bytes, bytes]], token: bytes) -> bool:
    values = [v for k, v in headers if k.lower() == b"authorization"]
    return len(values) == 1 and hmac.compare_digest(values[0], b"Bearer " + token)

def workflow_text(root: Path, name: str, include_policy: bool = True) -> str:
    pack = engineering_pack()
    return ((root / "AGENTS.md").read_text() + "\n\n" + pack.text("AGENTS.md") + "\n\n"
            if include_policy else "") + pack.workflow(name)

def template_text(root: Path, name: str) -> str:
    return engineering_pack().template(name)

def validate_receipt(receipt: dict, expected_id: str, expected_ticket: str, *, target_key="ticket") -> None:
    if str(UUID(expected_id)) != expected_id or receipt.get("run_id") != expected_id:
        raise ValueError("Run ID mismatch")
    if not expected_ticket or receipt.get(target_key) != expected_ticket:
        raise ValueError("Investigation target mismatch")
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

def configured_ui_token(mcp_token):
    enabled=os.environ.get("KB_ENABLE_UI","false").lower()
    if enabled not in {"true","false","1","0"}:
        raise ValueError("KB_ENABLE_UI must be true or false")
    if enabled in {"false","0"}:
        return None
    token=load_configured_token("KB_UI_TOKEN")
    if hmac.compare_digest(token,mcp_token):
        raise ValueError("KB_UI_TOKEN must differ from the MCP token")
    return token
