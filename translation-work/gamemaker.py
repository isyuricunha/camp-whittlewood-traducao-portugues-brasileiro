"""Strict read-only inspection of Camp Whittlewood's GameMaker container."""
from dataclasses import dataclass
import hashlib
import struct


@dataclass(frozen=True)
class Chunk:
    tag: bytes
    start: int
    end: int


def u32(data, offset):
    if not 0 <= offset <= len(data) - 4:
        raise ValueError(f"Campo fora do arquivo em {offset:#x}")
    return struct.unpack_from("<I", data, offset)[0]


class GameData:
    def __init__(self, data):
        self.data = data
        self.chunks = {}
        if data[:4] != b"FORM" or u32(data, 4) != len(data) - 8:
            raise ValueError("Tamanho FORM inválido")
        cursor = 8
        while cursor < len(data):
            tag = data[cursor:cursor + 4]
            start = cursor + 8
            end = start + u32(data, cursor + 4)
            if tag in self.chunks or end > len(data):
                raise ValueError(f"Chunk GameMaker inválido: {tag!r}")
            self.chunks[tag] = Chunk(tag, start, end)
            cursor = end
        required = {b"GEN8", b"STRG", b"LANG", b"CODE", b"FONT", b"TXTR"}
        if not required <= self.chunks.keys():
            raise ValueError("Faltam recursos obrigatórios do GameMaker")
        self.strings = self._strings()

    def pointers(self, tag):
        chunk = self.chunks[tag]
        count = u32(self.data, chunk.start)
        table_end = chunk.start + 4 + count * 4
        if table_end > chunk.end:
            raise ValueError(f"Tabela de ponteiros truncada: {tag!r}")
        offsets = tuple(u32(self.data, at) for at in range(chunk.start + 4, table_end, 4))
        if len(set(offsets)) != count or any(not table_end <= at < chunk.end for at in offsets):
            raise ValueError(f"Ponteiros inválidos: {tag!r}")
        return offsets

    def _strings(self):
        offsets = self.pointers(b"STRG")
        chunk = self.chunks[b"STRG"]
        ordered = sorted(offsets)
        decoded = {}
        for at, limit in zip(ordered, ordered[1:] + [chunk.end]):
            stop = at + 4 + u32(self.data, at)
            if stop >= limit or self.data[stop] != 0:
                raise ValueError(f"String fora dos limites ou sem terminador em {at:#x}")
            decoded[at] = self.data[at + 4:stop].decode("utf-8", errors="strict")
        return tuple(decoded[at] for at in offsets)

    def glyphs(self):
        offsets = self.pointers(b"FONT")
        if len(offsets) != 1 or "fnt_dialogue" not in self.strings:
            raise ValueError("Layout de fonte desconhecido")
        start = offsets[0]
        count = u32(self.data, start + 52)
        lower = start + 56 + count * 4
        upper = self.chunks[b"FONT"].end
        if lower > upper:
            raise ValueError("Tabela de glifos truncada")
        points = set()
        for entry in range(start + 56, lower, 4):
            glyph = u32(self.data, entry)
            if not lower <= glyph <= upper - 2:
                raise ValueError("Ponteiro de glifo inválido")
            points.add(struct.unpack_from("<H", self.data, glyph)[0])
        if len(points) != count:
            raise ValueError("Pontos de código de glifos duplicados")
        return frozenset(map(chr, points))

    def profile(self):
        return {
            "sha256": hashlib.sha256(self.data).hexdigest(),
            "chunks": [tag.decode("ascii") for tag in self.chunks],
            "strings": len(self.strings),
            "glyphs": len(self.glyphs()),
        }


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data_win", type=Path)
    args = cli.parse_args()
    print(json.dumps(GameData(args.data_win.read_bytes()).profile(), indent=2))
