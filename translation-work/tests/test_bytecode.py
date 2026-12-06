import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bytecode import string_references
from gamemaker import GameData


def fixture(opcode=0xC0, index=1):
    def chunk(tag, payload):
        return tag + struct.pack("<I", len(payload)) + payload

    sections = [chunk(b"GEN8", b"\x01\x11"), chunk(b"LANG", bytes(24))]
    start = 8 + sum(map(len, sections)) + 8
    name = b"fixture_scene"
    line = b"Example line."
    offsets = (start + 12, start + 17 + len(name))
    strings = struct.pack("<III", 2, *offsets)
    strings += struct.pack("<I", len(name)) + name + b"\0"
    strings += struct.pack("<I", len(line)) + line + b"\0"
    sections.append(chunk(b"STRG", strings))
    start = 8 + sum(map(len, sections)) + 8
    entry = start + 20
    code = struct.pack("<II", 1, entry)
    code += struct.pack("<III", (opcode << 24) | (6 << 16), index, 0x9D000000)
    code += struct.pack("<IIIiI", offsets[0] + 4, 12, 0, -24, 0)
    sections.extend([chunk(b"CODE", code), chunk(b"FONT", bytes(4)), chunk(b"TXTR", bytes(4))])
    body = b"".join(sections)
    return b"FORM" + struct.pack("<I", len(body)) + body


class BytecodeTest(unittest.TestCase):
    def test_preserves_native_context(self):
        game = GameData(fixture())
        self.assertEqual(game.strings, ("fixture_scene", "Example line."))
        self.assertEqual(
            string_references(game),
            {1: [{"code": "fixture_scene", "literal": 0, "offset": 0}]},
        )

    def test_rejects_unknown_opcode(self):
        with self.assertRaisesRegex(ValueError, "Instrução não suportada"):
            string_references(GameData(fixture(opcode=0xEF)))

    def test_rejects_dangling_reference(self):
        with self.assertRaisesRegex(ValueError, "Referência STRG inválida"):
            string_references(GameData(fixture(index=10)))

    def test_rejects_truncated_container(self):
        with self.assertRaisesRegex(ValueError, "Tamanho FORM inválido"):
            GameData(fixture()[:-1])


if __name__ == "__main__":
    unittest.main()
