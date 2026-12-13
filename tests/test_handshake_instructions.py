"""
TDD tests for Ticket 02: MCP Handshake Grilling Instructions.
Verifies that `mcp.instructions` on the FastMCP server instructs client agents
at initialization to grill the user upfront on all required CAD/FEA constraints
and preserve the Visual Verification Gate between Stage 1 and Stage 2.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.server import mcp


class TestHandshakeInstructions(unittest.TestCase):
    def test_instructions_is_non_empty_string(self):
        self.assertIsInstance(mcp.instructions, str)
        self.assertTrue(len(mcp.instructions.strip()) > 0)

    def test_instructions_cover_upfront_grilling_before_tool_calls(self):
        text = mcp.instructions.lower()
        # Must instruct upfront questioning / grilling before calling CAD or FEA tools
        self.assertTrue(
            "grill" in text or "clarify" in text or "ask" in text,
            "Instructions must tell the agent to question/grill the user upfront",
        )
        self.assertIn("before calling", text)

    def test_instructions_cover_all_required_constraints(self):
        text = mcp.instructions
        text_lower = text.lower()

        # 1. object_name
        self.assertIn("object_name", text)
        # 2. exact dimensions / geometry
        self.assertTrue(
            "dimension" in text_lower and "geometry" in text_lower,
            "Instructions must require exact dimensions and geometry",
        )
        # 3. material
        self.assertIn("material", text_lower)
        # 4. boundary_faces / anchor points
        self.assertIn("boundary_faces", text)
        self.assertTrue(
            "anchor" in text_lower or "support" in text_lower or "fixed" in text_lower,
            "Instructions must mention anchor/support/fixed boundary conditions",
        )
        # 5. load magnitude, direction, and location
        self.assertIn("load", text_lower)
        self.assertIn("magnitude", text_lower)
        self.assertIn("direction", text_lower)
        self.assertIn("location", text_lower)

    def test_instructions_preserve_visual_verification_gate(self):
        text_lower = mcp.instructions.lower()
        self.assertIn("preview.png", text_lower)
        self.assertIn("stage 1", text_lower)
        self.assertIn("stage 2", text_lower)
        self.assertTrue(
            "confirm" in text_lower or "verification" in text_lower,
            "Instructions must require user confirmation / visual verification between Stage 1 and Stage 2",
        )


if __name__ == "__main__":
    unittest.main()
