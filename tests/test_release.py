import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseConsistencyTests(unittest.TestCase):
    def test_readmes_mention_manifest_version(self):
        manifest = json.loads((ROOT / "custom_components/talento_smart_ble/manifest.json").read_text(encoding="utf-8"))
        for readme in ["README.md", "README.nl.md"]:
            with self.subTest(readme=readme):
                text = (ROOT / readme).read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"(?:Current version|Actuele versie): \*\*(\d{4}\.\d{1,2}\.\d+)\*\*", text), [manifest["version"]])

    def test_diagnostics_do_not_hardcode_a_version(self):
        source = (ROOT / "custom_components/talento_smart_ble/diagnostics.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"\d{4}\.\d{1,2}\.\d+")
        self.assertIn("async_get_integration", source)

    def test_current_version_has_release_notes(self):
        manifest = json.loads((ROOT / "custom_components/talento_smart_ble/manifest.json").read_text(encoding="utf-8"))
        notes = ROOT / "release-notes" / f"v{manifest['version']}.md"
        self.assertTrue(notes.is_file(), f"Add {notes.relative_to(ROOT)}")
        self.assertGreater(len(notes.read_text(encoding="utf-8").strip()), 0)

    def test_hacs_installs_the_release_zip_the_workflow_builds(self):
        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertTrue(hacs["zip_release"])
        self.assertEqual(hacs["filename"], "talento_smart_ble.zip")
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn("json.load(open('hacs.json'))['filename']", workflow)
        self.assertIn("cd custom_components/talento_smart_ble", workflow)
        self.assertEqual(workflow.count('gh release create "$GITHUB_REF_NAME" "$ZIP_FILE"'), 2)


if __name__ == "__main__":
    unittest.main()
