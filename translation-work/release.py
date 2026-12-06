"""Publish a previously verified build from the canonical GitHub branch."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from deployment import MEMBERS, verified_output


STABLE = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SHA = re.compile(r"[0-9a-f]{40}")
ASSET = "PTBR.zip"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Github:
    def __init__(self, repository, token, opener=None):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) or not token:
            raise ValueError("Repositório ou token do GitHub ausente ou inválido")
        self.base = "https://api.github.com/repos/" + repository
        self.upload_base = "https://uploads.github.com/repos/" + repository
        self.web = "https://github.com/" + repository
        self.token = token
        self.opener = opener or build_opener(NoRedirect()).open

    def request(self, method, url, payload=None, *, missing=False, upload=False):
        allowed = self.upload_base if upload else self.base
        if url != allowed and not url.startswith(allowed + "/"):
            raise ValueError("Endpoint GitHub fora do repositório autorizado")
        data = payload if upload or payload is None else json.dumps(payload).encode()
        request = Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/zip" if upload else "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "camp-whittlewood-release",
        })
        for attempt in range(3):
            try:
                with self.opener(request, timeout=45) as response:
                    return json.loads(response.read())
            except HTTPError as error:
                error.close()
                if missing and error.code == 404:
                    return None
                if method != "GET" or error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                    raise ValueError(f"GitHub {method} {urlsplit(url).path}: HTTP {error.code}") from error
            except URLError as error:
                if method != "GET" or attempt == 2:
                    raise ValueError(f"GitHub {method} {urlsplit(url).path}: falha de conexão") from error
            time.sleep(2 ** attempt)
        raise AssertionError("Estado de retry inválido")

    def get(self, endpoint="", **kwargs):
        return self.request("GET", self.base + endpoint, **kwargs)

    def pages(self, endpoint):
        page = 1
        while True:
            results = self.get(f"{endpoint}?per_page=100&page={page}")
            if not isinstance(results, list):
                raise ValueError("Resposta paginada inválida")
            yield from results
            if len(results) != 100:
                return
            page += 1


def package(root, outputs):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_STORED) as archive:
        for name in MEMBERS:
            data = (root / "PTBR" / name).read_bytes()
            if sha256(data).hexdigest() != outputs[name]:
                raise ValueError(f"Arquivo alterado durante o empacotamento: {name}")
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_STORED
            archive.writestr(entry, data)
    bundle = stream.getvalue()
    with ZipFile(BytesIO(bundle)) as archive:
        if archive.namelist() != list(MEMBERS) or archive.testzip():
            raise ValueError("ZIP com inventário ou CRC inválidos")
        if any(sha256(archive.read(name)).hexdigest() != outputs[name] for name in MEMBERS):
            raise ValueError("ZIP diverge dos hashes da saída")
    return bundle


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)


def tree(root, commit):
    return git(root, "rev-parse", f"{commit}:PTBR").decode().strip()


def catalog(root, commit):
    prefix = "translation-work/translations/"
    result = {}
    for entry in git(root, "ls-tree", "-z", "-r", "--name-only", commit, prefix).decode().split("\0"):
        if not re.fullmatch(re.escape(prefix) + r"batch-[0-9]{4,}\.jsonl", entry):
            continue
        for raw in git(root, "show", f"{commit}:{entry}").splitlines():
            row = json.loads(raw)
            if row["id"] in result:
                raise ValueError("Identidade duplicada no histórico publicado")
            result[row["id"]] = (row["category"], row["PTBR"])
    return result


def notes(web, tag, previous, old, current, source):
    counts = Counter()
    labels = {"diálogo": "Diálogos", "interface": "Interface", "personagem": "Rótulos de personagens", "inventário": "Inventário"}
    if previous:
        for identifier in old.keys() | current.keys():
            if old.get(identifier) != current.get(identifier):
                value = current.get(identifier, old.get(identifier))
                change = "incluídos" if identifier not in old else "removidos" if identifier not in current else "revistos"
                counts[labels.get(value[0], "Textos"), change] += 1
    else:
        for category, _ in current.values():
            counts[labels.get(category, "Textos"), "incluídos"] += 1
    changes = "\n".join(f"- **{category}** — {count} textos {change}."
                        for (category, change), count in sorted(counts.items()))
    if not changes:
        changes = "- Arquivos da tradução atualizados sem alteração no texto em português."
    compare = f"\n\n[Comparar {previous} e {tag}]({web}/compare/{previous}...{tag})" if previous else ""
    return f"""# Camp Whittlewood — Português Brasileiro {tag}

Tradução dos textos de jogo para a edição Windows indicada abaixo.

## 📦 Download

[Baixar PTBR.zip]({web}/releases/download/{tag}/PTBR.zip). Os arquivos “Source code” contêm o projeto.

## ✨ O que mudou

{changes}{compare}

## 🛠️ Como instalar ou atualizar

Feche o jogo, guarde uma cópia do `data.win` original e extraia o conteúdo do ZIP na pasta de `CampWhittlewood.exe`. [Guia completo]({web})

## 🎮 Compatibilidade

Pacote compilado a partir da revisão Windows cujo `data.win` original tem SHA-256 `{source}`.

## 💬 Comunidade e suporte

[Discord Vai Brasil](https://discord.gg/uFEwSMwUYb) · [Relatar problema]({web}/issues)

Apoio voluntário por Pix em `pix@yuricunha.com`. [Licença e créditos]({web}#-licença)
"""


def check_asset(api, release_id, bundle, *, optional=False):
    assets = list(api.pages(f"/releases/{release_id}/assets"))
    if not assets and optional:
        return False
    if len(assets) != 1 or assets[0]["name"] != ASSET:
        raise ValueError("Conjunto inesperado de anexos na release")
    asset = assets[0]
    if (asset["state"] != "uploaded" or asset["size"] != len(bundle)
            or asset.get("digest") != "sha256:" + sha256(bundle).hexdigest()):
        raise ValueError("Anexo no GitHub diverge do pacote verificado")
    return True


def publish(root, api, commit, ref, check, line, digest):
    if not SHA.fullmatch(commit) or git(root, "rev-parse", "HEAD").decode().strip() != commit:
        raise ValueError("Checkout diverge do commit selecionado")
    if git(root, "status", "--porcelain", "--untracked-files=no").strip():
        raise ValueError("Checkout tem alterações rastreadas")
    if git(root, "ls-files", "--", "PTBR").decode().splitlines() != sorted("PTBR/" + m for m in MEMBERS):
        raise ValueError("Arquivos PTBR não correspondem aos arquivos versionados")
    proof = verified_output(root, check, line, digest)
    bundle = package(root, proof["outputs"])
    branch = api.get()["default_branch"]
    if ref != "refs/heads/" + branch:
        raise ValueError("A publicação exige o branch padrão")

    def require_tip():
        if api.get("/commits/" + quote(branch, safe=""))["sha"] != commit:
            raise ValueError("O branch padrão avançou para outro commit")

    require_tip()
    releases = list(api.pages("/releases"))
    stable = []
    for item in releases:
        match = STABLE.fullmatch(item["tag_name"])
        if match and not item["draft"] and not item["prerelease"]:
            stable.append((tuple(map(int, match.groups())), item))
    previous = None
    old = {}
    version = (1, 0, 0)
    if stable:
        if len({v for v, _ in stable}) != len(stable):
            raise ValueError("Versões publicadas duplicadas")
        (major, minor, patch), last = max(stable, key=lambda item: item[0])
        previous = last["tag_name"]
        previous_sha = git(root, "rev-parse", f"refs/tags/{previous}^{{commit}}").decode().strip()
        remote_previous = api.get("/commits/" + quote(previous, safe=""))["sha"]
        if remote_previous != previous_sha:
            raise ValueError("A tag publicada diverge da tag no checkout")
        if subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", previous_sha, commit],
                          check=False).returncode != 0:
            raise ValueError("A release anterior não é ancestral do candidato")
        if tree(root, previous_sha) == tree(root, commit):
            check_asset(api, last["id"], bundle)
            return {"unchanged": True, "tag": previous}
        old = catalog(root, previous_sha)
        version = (major, minor, patch + 1)

    tag = "v" + ".".join(map(str, version))
    tag_path = "/git/ref/tags/" + quote(tag, safe="")
    existing = api.get(tag_path, missing=True)
    if existing is not None and (existing["object"]["sha"] != commit or existing["object"]["type"] != "commit"):
        raise ValueError("A próxima tag já aponta para outro objeto")
    candidates = [item for item in releases if item["tag_name"] == tag]
    if len(candidates) > 1 or any(not item["draft"] or item["target_commitish"] != commit for item in candidates):
        raise ValueError("Release existente diverge do candidato")
    body = notes(api.web, tag, previous, old, catalog(root, commit), proof["source_sha256"])
    metadata = {"tag_name": tag, "target_commitish": commit, "name": f"Camp Whittlewood — PT-BR {tag}",
                "body": body, "draft": True, "prerelease": False}
    require_tip()
    release = candidates[0] if candidates else api.request("POST", api.base + "/releases", metadata)
    endpoint = f"/releases/{release['id']}"
    if not check_asset(api, release["id"], bundle, optional=True):
        upload_url = api.upload_base + endpoint + "/assets?" + urlencode({"name": ASSET})
        api.request("POST", upload_url, bundle, upload=True)
        check_asset(api, release["id"], bundle)
    require_tip()
    current_tag = api.get(tag_path, missing=True)
    if current_tag is not None and (current_tag["object"]["sha"] != commit
                                    or current_tag["object"]["type"] != "commit"):
        raise ValueError("A tag foi alterada durante a preparação")
    api.request("PATCH", api.base + endpoint, dict(metadata, draft=False))
    published = api.get(endpoint)
    verified_tag = api.get(tag_path)
    if (published["draft"] or published["tag_name"] != tag or verified_tag["object"]["sha"] != commit
            or verified_tag["object"]["type"] != "commit"):
        raise ValueError("A publicação ou a tag não pôde ser confirmada")
    check_asset(api, release["id"], bundle)
    return {"unchanged": False, "tag": tag}


def main():
    from toolkit import ROOT, check, digest, line

    try:
        api = Github(os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GH_TOKEN", ""))
        result = publish(ROOT, api, os.environ["GITHUB_SHA"], os.environ["GITHUB_REF"], check, line, digest)
        print(line(result), end="")
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Erro na release: {error}") from error


if __name__ == "__main__":
    main()
