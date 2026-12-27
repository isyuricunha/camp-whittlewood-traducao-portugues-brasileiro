import hashlib
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
LICENSE_SHA256 = "e66c269d4819aaab34b49ef5220c4ddab6756f21bb5180761a4eb8561f2b7bbd"
PUBLIC_FORBIDDEN = re.compile(
    r"\b(?:Ella|Sayuri|Codex|ChatGPT|LLM|JSONL)\b|"
    r"(?:traduzid[oa]|testad[oa]|concluíd[oa]) por Yuri",
    re.IGNORECASE,
)


class PublicDocumentationTest(unittest.TestCase):
    def test_readme_publication_links_and_safety(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIsNone(PUBLIC_FORBIDDEN.search(readme))
        self.assertEqual(len(re.findall(r"(?m)^# ", readme)), 1)
        art = re.findall(r"!\[([^\]]+)\]\((https://[^)]+)\)", readme)
        self.assertEqual(len(art), 1)
        self.assertIn("Camp Whittlewood", art[0][0])
        self.assertIn("/4813190/", art[0][1])
        self.assertIn("/releases)", readme)
        self.assertIn("Quando houver uma versão disponível", readme)
        self.assertIn("https://discord.gg/uFEwSMwUYb", readme)
        self.assertIn("https://traducao.yuricunha.com/", readme)
        for name in ("LICENSE", "GAME-DEVELOPER-PERMISSION.md", "CONTRIBUTING.md"):
            self.assertIn(f"]({name})", readme)
            self.assertTrue((ROOT / name).is_file())
        self.assertRegex("Tradução concluída por Yuri.", PUBLIC_FORBIDDEN)
        self.assertRegex("Tradução com Codex.", PUBLIC_FORBIDDEN)
        self.assertIsNone(PUBLIC_FORBIDDEN.search("Coordenação e manutenção — Yuri Cunha."))

    def test_license_and_explicit_contribution_process(self):
        self.assertEqual(hashlib.sha256((ROOT / "LICENSE-CONTENT").read_bytes()).hexdigest(), LICENSE_SHA256)
        permission = (ROOT / "GAME-DEVELOPER-PERMISSION.md").read_text(encoding="utf-8")
        self.assertIn("NickSchemes", permission)
        self.assertIn("Camp Whittlewood (Steam App 4813190)", permission)
        self.assertIn("royalty-free", permission)
        self.assertIn("only if its copyright holder has affirmatively accepted", permission)
        self.assertNotIn("**Template notice:**", permission)
        contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        self.assertIn("sozinho, não registra consentimento", contributing)
        form = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
        self.assertIn("declaração afirmativa", form)
        self.assertNotIn("[x]", form.lower())
