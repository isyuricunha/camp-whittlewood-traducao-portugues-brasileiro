"""Small redo journal with atomic file replacement and an OS file lock."""
from base64 import b64decode, b64encode
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import time
from uuid import uuid4


def hash_bytes(data):
    return sha256(data).hexdigest() if data is not None else None


def read(path):
    return path.read_bytes() if path.exists() else None


def replace(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=".write-")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class Journal:
    MAX_SNAPSHOTS = 12
    MAX_BYTES = 24 * 1024 * 1024

    def __init__(self, root):
        self.root = root.resolve()
        self.state = self.root / ".translation-state"
        self.active = self.state / "transaction.json"
        self.history = self.state / "history"

    def target(self, name):
        if not re.fullmatch(r"(?:EN/data\.win|PTBR/(?:data\.win|OFL-Russo-One\.txt)|translation-work/(?:build-manifest\.json|translations/(?:batch-[0-9]{4,}\.jsonl|manifest\.json|review\.jsonl|last-diff\.json)))", name):
            raise ValueError(f"Destino fora da lista permitida: {name}")
        path = self.root / name
        if path.resolve() != path or (path.exists() and not path.is_file()):
            raise ValueError(f"Destino inválido ou redirecionado: {name}")
        return path

    @contextmanager
    def locked(self, *, read_only=False):
        if self.state.is_symlink() or self.state.resolve() != self.state:
            raise ValueError("Diretório de estado redirecionado")
        lock = self.state / "transaction.lock"
        if read_only and not lock.exists() and not lock.is_symlink():
            if self.active.exists() or self.history.exists():
                raise ValueError("Estado de transação sem arquivo de trava")
            yield
            return
        self.state.mkdir(exist_ok=True)
        if lock.is_symlink():
            raise ValueError("Arquivo de trava redirecionado")
        with lock.open("rb" if read_only else "a+b") as stream:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBRLCK if read_only else msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, (fcntl.LOCK_SH if read_only else fcntl.LOCK_EX) | fcntl.LOCK_NB)
            yield

    def guard(self):
        if self.active.exists() or self.active.is_symlink():
            raise ValueError("Transação pendente. Execute recover antes de continuar")

    def decode(self, raw):
        receipt = json.loads(raw)
        if receipt["schema"] not in (2, 3) or not re.fullmatch(r"[0-9]{20}-[a-f0-9]{32}", receipt["id"]):
            raise ValueError("Versão ou identidade de journal desconhecida")
        values = {}
        for entry in receipt["entries"]:
            target = self.target(entry["path"])
            if receipt["schema"] == 2:
                before, after = (entry[key].encode("utf-8") for key in ("before_data", "after_data"))
            else:
                before, after = (None if entry[key] is None else b64decode(entry[key], validate=True)
                                 for key in ("before_data", "after_data"))
            if target in values or (hash_bytes(before), hash_bytes(after)) != (entry["before"], entry["after"]):
                raise ValueError("Journal corrompido")
            values[target] = before, after
        if not values:
            raise ValueError("Journal vazio")
        return receipt["id"], values

    def snapshots(self):
        if self.history.is_symlink() or self.history.resolve() != self.history:
            raise ValueError("Histórico redirecionado")
        if not self.history.exists():
            return []
        results = []
        for path in sorted(self.history.iterdir(), reverse=True):
            if path.is_symlink() or not path.is_file() or not re.fullmatch(r"[0-9]{20}-[a-f0-9]{32}\.json", path.name):
                raise ValueError(f"Arquivo inesperado no histórico: {path.name}")
            raw = path.read_bytes()
            identifier, _ = self.decode(raw)
            if path.stem != identifier:
                raise ValueError(f"Recibo com nome incorreto: {path.name}")
            results.append((path, len(raw)))
        return results

    def prune(self, *, dry_run=False):
        self.guard()
        kept = used = 0
        eligible = []
        for path, size in self.snapshots():
            if not eligible and kept < self.MAX_SNAPSHOTS and used + size <= self.MAX_BYTES:
                kept += 1
                used += size
            elif not kept:
                raise ValueError("O único ponto de recuperação disponível excede o orçamento")
            else:
                eligible.append((path, size))
        if not dry_run:
            for path, _ in eligible:
                path.unlink()
        return {"snapshots": len(eligible), "bytes": sum(size for _, size in eligible),
                "dry_run": dry_run}

    def commit(self, changes):
        self.guard()
        entries = []
        for name, (before, after) in sorted(changes.items()):
            if before == after:
                continue
            if read(self.target(name)) != before:
                raise ValueError(f"Alteração concorrente: {name}")
            entries.append({"path": name, "before": hash_bytes(before), "after": hash_bytes(after),
                            "before_data": None if before is None else b64encode(before).decode("ascii"),
                            "after_data": None if after is None else b64encode(after).decode("ascii")})
        if not entries:
            return 0
        self.snapshots()
        identifier = f"{time.time_ns():020d}-{uuid4().hex}"
        raw = json.dumps({"schema": 3, "id": identifier, "entries": entries},
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(raw) > self.MAX_BYTES:
            raise ValueError("A transação excede o orçamento de recuperação")
        replace(self.active, raw)
        return self.recover()

    def recover(self):
        if self.active.is_symlink():
            raise ValueError("Journal redirecionado")
        if not self.active.exists():
            return 0
        raw = self.active.read_bytes()
        identifier, values = self.decode(raw)
        self.snapshots()
        snapshot = self.history / f"{identifier}.json"
        if snapshot.exists() and read(snapshot) != raw:
            raise ValueError("O recibo arquivado diverge da transação pendente")
        writes = {}
        for target, (before, after) in values.items():
            current = read(target)
            if current == after:
                continue
            if current != before:
                raise ValueError(f"Conflito durante a recuperação: {target.relative_to(self.root)}")
            writes[target] = after
        for target, after in writes.items():
            replace(target, after)
        if not snapshot.exists():
            replace(snapshot, raw)
        self.active.unlink()
        self.prune()
        return len(values)

    def rollback(self):
        self.guard()
        snapshots = self.snapshots()
        if not snapshots:
            raise ValueError("Nenhuma transação completa para reverter")
        path, _ = snapshots[0]
        identifier, values = self.decode(path.read_bytes())
        if any(path.relative_to(self.root).parts[0] == "PTBR" for path in values):
            raise ValueError("Para substituir PTBR, restaure a geração desejada e execute build")
        count = self.commit({p.relative_to(self.root).as_posix(): (after, before)
                             for p, (before, after) in values.items()})
        return {"rolled_back": identifier, "files": count}
