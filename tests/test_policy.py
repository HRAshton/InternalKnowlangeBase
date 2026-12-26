import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from uuid import uuid4
from gateway.policy import authorized, load_token, load_configured_token, template_text, workflow_text, validate_receipt, WORKFLOWS, TEMPLATES, check_tool_call

ROOT = Path(__file__).resolve().parents[1]

class PolicyTests(unittest.TestCase):
    def test_auth(self):
        token = b"a" * 64
        self.assertTrue(authorized([(b"authorization", b"Bearer " + token)], token))
        self.assertFalse(authorized([], token))
        self.assertFalse(authorized([(b"authorization", b"Bearer wrong")], token))
        self.assertFalse(authorized([(b"authorization", b"Bearer " + token)] * 2, token))

    def test_token(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "token"
            p.write_bytes(b"a" * 64 + b"\n")
            self.assertEqual(load_token(str(p)), b"a" * 64)
            p.write_bytes(b"short")
            with self.assertRaises(ValueError):
                load_token(str(p))

    def test_configured_token(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "token"
            path.write_bytes(b"a" * 64 + b"\n")
            for env, expected in (
                ({"KB_TOKEN": "b" * 64}, b"b" * 64),
                ({"KB_TOKEN_FILE": str(path)}, b"a" * 64),
                ({"KB_TOKEN": "", "KB_TOKEN_FILE": str(path)}, b"a" * 64),
                ({"KB_TOKEN": "b" * 64, "KB_TOKEN_FILE": str(path)}, b"b" * 64),
            ):
                with patch.dict("os.environ", env, clear=True):
                    self.assertEqual(load_configured_token(), expected)
            for env in ({}, {"KB_TOKEN": ""}, {"KB_TOKEN": "short"},
                        {"KB_TOKEN": "x" * 64}, {"KB_TOKEN": "é" * 64},
                        {"KB_TOKEN": " " + "a" * 64},
                        {"KB_TOKEN": "bad", "KB_TOKEN_FILE": str(path)},
                        {"KB_TOKEN_FILE": str(path) + ".missing"}):
                with patch.dict("os.environ", env, clear=True):
                    with self.assertRaises(ValueError):
                        load_configured_token()

    def test_workflows_and_templates(self):
        for key in WORKFLOWS:
            self.assertIn("read-only", workflow_text(ROOT, key))
        for key in TEMPLATES:
            self.assertIn("```json", template_text(ROOT, key))
        with self.assertRaises(ValueError):
            workflow_text(ROOT, "../../secrets")
        with self.assertRaises(ValueError):
            template_text(ROOT, "../AGENTS")

    def test_tool_policy(self):
        check_tool_call("search_notes", {})
        check_tool_call("write_note", {"project": "main"})
        check_tool_call("edit_note", {"expected_checksum": "revision"})
        for name, arguments in (
            ("delete_note", {}), ("create_project", {}),
            ("edit_note", {}), ("write_note", {"overwrite": True}),
            ("write_note", {"project": "other"}),
        ):
            with self.assertRaises(ValueError):
                check_tool_call(name, arguments)

    def test_receipt(self):
        uid = str(uuid4())
        receipt = dict(run_id=uid, ticket="demo/DEMO-1", outcome="partial",
                       summary="Test", evidence=[], limitations=["blocked"],
                       finding_refs=[], rejected_hypotheses=[])
        validate_receipt(receipt, uid, "demo/DEMO-1")
        for mutation in ({"run_id": str(uuid4())}, {"ticket": "wrong"},
                         {"limitations": []}, {"outcome": "complete"},
                         {"finding_refs": None}):
            with self.assertRaises(ValueError):
                validate_receipt(receipt | mutation, uid, "demo/DEMO-1")

if __name__ == "__main__":
    unittest.main()
