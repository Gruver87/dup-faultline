"""TDQS hygiene for Faultline MCP tools/list (Glama-oriented enrichment)."""

from __future__ import annotations

import unittest

from faultline.mcp_server import TOOLS, _TOOLS_RAW
from faultline.mcp_tdqs import MIN_DESC_LEN, TOOL_SPECS, enrich_tools, hygiene_errors


class TestMcpTdqs(unittest.TestCase):
    def test_enriched_tools_pass_hygiene(self) -> None:
        errs = hygiene_errors(TOOLS)
        self.assertEqual(errs, [], msg="\n".join(errs))

    def test_tool_count_matches_specs(self) -> None:
        names = {t["name"] for t in TOOLS}
        self.assertEqual(names, set(TOOL_SPECS))
        self.assertEqual(len(TOOLS), 12)

    def test_every_tool_has_long_desc_and_annotations(self) -> None:
        for t in TOOLS:
            self.assertGreaterEqual(len(t["description"]), MIN_DESC_LEN, t["name"])
            ann = t["annotations"]
            for hint in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
                self.assertIsInstance(ann[hint], bool, f"{t['name']}.{hint}")
            self.assertTrue(ann.get("title"))
            self.assertFalse(ann["destructiveHint"], t["name"])
            for prop_name, prop in (t["inputSchema"].get("properties") or {}).items():
                self.assertTrue(
                    str(prop.get("description") or "").strip(),
                    f"{t['name']}.{prop_name}",
                )

    def test_enrich_is_idempotent(self) -> None:
        once = enrich_tools(_TOOLS_RAW)
        twice = enrich_tools(once)
        self.assertEqual(
            [t["description"] for t in once],
            [t["description"] for t in twice],
        )


if __name__ == "__main__":
    unittest.main()
