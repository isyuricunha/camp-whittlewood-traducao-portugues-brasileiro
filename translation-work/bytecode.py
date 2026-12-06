"""Read GameMaker VM string operands with their native code context."""
from collections import defaultdict
import struct

from gamemaker import u32


# GameMaker VM bytecode 17. Reference: UndertaleModLib/Models/UndertaleCode.cs.
SINGLE_WORD = frozenset(range(0x07, 0x16)) | {
    0x84, 0x86, 0x99, 0x9C, 0x9D, 0x9E, 0xB6, 0xB7, 0xB8, 0xBA, 0xBB,
}
PUSH = {0xC0, 0xC1, 0xC2, 0xC3}
PUSH_WORDS = {0: 3, 2: 2, 3: 3, 5: 2, 6: 2, 15: 1}


def string_references(game):
    data = game.data
    if data[game.chunks[b"GEN8"].start + 1] != 17:
        raise ValueError("Versão de bytecode não suportada")
    names = dict(zip(game.pointers(b"STRG"), game.strings))
    chunk = game.chunks[b"CODE"]
    entries = game.pointers(b"CODE")
    references = defaultdict(list)
    read_blobs = set()
    code_limit = min(entries, default=chunk.end)
    for entry in entries:
        if entry + 20 > chunk.end:
            raise ValueError("Registro CODE truncado")
        name = names.get(u32(data, entry) - 4)
        if not name:
            raise ValueError("Nome de registro CODE inválido")
        length = u32(data, entry + 4)
        start = entry + 12 + struct.unpack_from("<i", data, entry + 12)[0]
        end = start + length
        if not length:
            continue
        if not chunk.start + 4 + 4 * len(entries) <= start < end <= code_limit or length % 4:
            raise ValueError(f"Intervalo de instruções inválido: {name}")
        if (start, end) in read_blobs:
            continue
        read_blobs.add((start, end))
        cursor = start
        ordinal = 0
        while cursor < end:
            kind = data[cursor + 2] & 15
            opcode = data[cursor + 3]
            if opcode in PUSH and kind in PUSH_WORDS:
                words = PUSH_WORDS[kind]
            elif opcode in SINGLE_WORD:
                words = 1
            elif opcode == 0x45:
                words = 1 if kind == 15 else 2
            elif opcode == 0xD9:
                words = 2
            elif opcode == 0xFF:
                words = 2 if kind == 2 else 1
            else:
                raise ValueError(f"Instrução não suportada: {opcode:#x}/{kind} em {name}+{cursor-start:#x}")
            if cursor + 4 * words > end:
                raise ValueError(f"Instrução truncada: {name}+{cursor-start:#x}")
            if opcode == 0xC0 and kind == 6:
                index = u32(data, cursor + 4)
                if index >= len(game.strings):
                    raise ValueError(f"Referência STRG inválida: {name}+{cursor-start:#x}")
                references[index].append({"code": name, "literal": ordinal, "offset": cursor-start})
                ordinal += 1
            cursor += 4 * words
    return dict(references)
