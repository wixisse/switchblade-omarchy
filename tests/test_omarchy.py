"""Unit tests for switchblade-omarchy (run: python3 -m unittest discover -s tests)."""
import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin" / "switchblade-omarchy"


def load_module():
    loader = importlib.machinery.SourceFileLoader("switchblade_omarchy", str(BIN))
    spec = importlib.util.spec_from_loader("switchblade_omarchy", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


m = load_module()


class JsoncTests(unittest.TestCase):
    def test_strip_jsonc_handles_comments_trailing_commas_and_urls(self):
        raw = """{
          // a comment
          "a": {"label": "A // not a comment", "n": 1,},
          /* block */
          "b": {"label": "http://example.com",},
        }"""
        import json
        parsed = json.loads(m.strip_jsonc(raw))
        self.assertEqual(parsed["a"]["label"], "A // not a comment")
        self.assertEqual(parsed["b"]["label"], "http://example.com")


class MenuTests(unittest.TestCase):
    def test_load_menu_merges_user_extension_fields(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            menu_file = root / "menu.jsonc"
            menu_file.write_text('{"appearance": {"label": "Appearance", "icon": "x"}, "system.shutdown": {"label": "Shutdown", "action": "shutdown"}}')
            ext_dir = root / "ext"
            ext_dir.mkdir()
            (ext_dir / "personal.jsonc").write_text('{"appearance": {"icon": "y"}, "personal.notes": {"label": "Notes", "action": "editor"}}')
            old_menu, old_ext = m.MENU_DEFAULT, m.USER_EXT_DIR
            try:
                m.MENU_DEFAULT, m.USER_EXT_DIR = menu_file, ext_dir
                menu = m.load_menu()
                self.assertEqual(menu["appearance"]["icon"], "y")
                self.assertEqual(menu["appearance"]["label"], "Appearance")
                self.assertEqual(menu["personal.notes"]["action"], "editor")
            finally:
                m.MENU_DEFAULT, m.USER_EXT_DIR = old_menu, old_ext

    def test_build_commands_kinds_confirmations_and_breadcrumbs(self):
        menu = {
            "system": {"label": "System", "icon": "P"},
            "system.shutdown": {"label": "Shutdown", "icon": "Q", "action": "systemctl poweroff"},
            "system.suspend": {"label": "Suspend", "icon": "R", "when": "true", "checked": "true", "action": "systemctl suspend"},
            "appearance": {"label": "Appearance", "icon": "A"},
            "appearance.font": {"label": "Font", "icon": "f", "provider": "fonts"},
            "personal.notes": {"label": "Notes", "icon": "N", "action": "editor"},
        }
        old_run = m.run_bash
        try:
            m.run_bash = lambda *a, **k: ""
            cmds = m.build_commands(menu)
        finally:
            m.run_bash = old_run
        by_id = {c["data_id"]: c for c in cmds}
        self.assertEqual(by_id["system.shutdown"]["kind"], "action")
        self.assertTrue(by_id["system.shutdown"]["confirm"])
        self.assertFalse(by_id["system.suspend"]["confirm"])
        self.assertEqual(by_id["system.suspend"]["when"], "true")
        self.assertEqual(by_id["appearance.font"]["kind"], "menu")
        self.assertEqual(by_id["appearance.font"]["subtitle"], "Browse Font in Omarchy menu · Appearance › Font")
        self.assertEqual(by_id["personal.notes"]["subtitle"], "Personal › Notes")
        self.assertIn("omarchy.menu", by_id)
        self.assertEqual(by_id["omarchy.menu"]["action"], "omarchy menu toggle")

    def test_confirm_ids_include_destructive_system_actions(self):
        for key in ("system.shutdown", "system.reboot", "system.logout", "system.firmware", "remove.factory-reset"):
            self.assertIn(key, m.CONFIRM_IDS)


class ProviderTests(unittest.TestCase):
    def test_parse_provider_rows(self):
        rows = m.parse_provider_rows("JetBrains Mono\tJetBrains Mono\tDejaVu\n\nFira\tFira\t\n")
        self.assertEqual(rows[0], ("JetBrains Mono", "JetBrains Mono", "DejaVu", ""))
        self.assertEqual(rows[1], ("Fira", "Fira", "", ""))

    def test_collect_provider_commands_from_tsv(self):
        menu = {
            "appearance": {"label": "Appearance", "icon": "A"},
            "appearance.font": {"label": "Font", "icon": "f", "provider": "fonts"},
            "setup": {"label": "Setup", "icon": "S"},
            "setup.region": {"label": "Region", "icon": "R"},
            "setup.region.language": {"label": "Language", "icon": "L", "provider": "languages"},
        }
        outputs = {
            "fonts": "Maple Mono\tMaple Mono\tMaple Mono\nIosevka\tIosevka\t\n",
            "languages": "English\ten\ten\tEnglish\nDeutsch\tde\ten\tGerman\n",
        }

        def fake_run(cmd, timeout=12.0):
            if "omarchy-font-list" in cmd:
                return outputs["fonts"]
            if "omarchy-language list" in cmd:
                return outputs["languages"]
            return ""

        old = m.run_bash
        try:
            m.run_bash = fake_run
            cmds = m.collect_provider_commands(menu)
        finally:
            m.run_bash = old
        by_slug = {c["slug"]: c for c in cmds}
        self.assertEqual(by_slug["provider-fonts-maple-mono"]["action"], "omarchy-font-set 'Maple Mono'")
        self.assertIn("current", by_slug["provider-fonts-maple-mono"]["subtitle"])
        self.assertEqual(by_slug["provider-languages-de"]["action"], "omarchy-language de")
        self.assertIn("german", by_slug["provider-languages-de"]["keywords"])

    def test_collect_theme_commands_and_swatch(self):
        menu = {"appearance": {"label": "Appearance"}, "appearance.theme": {"label": "Theme", "icon": "T"}}

        def fake_run(cmd, timeout=12.0):
            if "--print-rows" in cmd:
                return "/tmp/previews/jade-horse.png\t/tmp/thumb.jpg\n/tmp/previews/abstract-black.png\t/tmp/t.jpg\n"
            return ""

        old = m.run_bash
        try:
            m.run_bash = fake_run
            cmds = m.collect_theme_commands(menu)
        finally:
            m.run_bash = old
        by_slug = {c["slug"]: c for c in cmds}
        self.assertIn("theme-jade-horse", by_slug)
        self.assertEqual(by_slug["theme-jade-horse"]["title"], "Jade Horse")
        self.assertEqual(by_slug["theme-jade-horse"]["action"], "omarchy-theme-set jade-horse")
        self.assertIn("theme.picker", {c["data_id"] for c in cmds})


class CornerTests(unittest.TestCase):
    def test_tile_geometry_rounded_vs_sharp(self):
        S = m.ICON_SIZE * m.SUPERSAMPLE
        try:
            m.CORNER_STYLE = "rounded"
            margin, radius = m.tile_geometry(S)
            self.assertEqual(margin, 0)
            self.assertEqual(radius, round(S * 5 / 30))
            m.CORNER_STYLE = "sharp"
            margin, radius = m.tile_geometry(S)
            self.assertGreater(margin, 0)
            self.assertLess(radius, round(S * 5 / 30) - 20)
        finally:
            m.CORNER_STYLE = "rounded"

    def test_detect_omarchy_corners(self):
        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            toggles = state / "omarchy" / "toggles" / "hypr"
            toggles.mkdir(parents=True)
            old_state, old_run = m.STATE_HOME, m.run_bash
            try:
                m.STATE_HOME = state
                m.run_bash = lambda *a, **k: "theme"
                self.assertEqual(m.detect_omarchy_corners(), "rounded")
                (toggles / "corners-sharp.lua").write_text("x")
                self.assertEqual(m.detect_omarchy_corners(), "sharp")
                self.assertEqual(m.resolve_corners("rounded"), "rounded")
                self.assertEqual(m.resolve_corners("auto"), "sharp")
            finally:
                m.STATE_HOME, m.run_bash = old_state, old_run

    def test_render_glyph_and_swatch_icons(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "icon.png"
            old = m.CORNER_STYLE
            try:
                for style in ("rounded", "sharp"):
                    m.CORNER_STYLE = style
                    m.render_glyph_tile("\U000f0e0c", (190, 128, 255), False, out)
                    im = Image.open(out)
                    self.assertEqual(im.size, (128, 128))
                    self.assertEqual(im.mode, "RGBA")
                    # Corner pixel stays transparent; centre is opaque.
                    self.assertEqual(im.getpixel((0, 0))[3], 0)
                    self.assertGreater(im.getpixel((64, 64))[3], 0)
                m.render_theme_swatch({"background": "#1f1f1c", "foreground": "#d9d6cb", "accent": "#7f9fc2", "red": "#d0705d", "green": "#7fa07a", "blue": "#7f9fc2"}, (255, 190, 92), out)
                im = Image.open(out)
                self.assertEqual(im.size, (128, 128))
                self.assertGreater(im.getpixel((64, 64))[3], 0)
            finally:
                m.CORNER_STYLE = old


if __name__ == "__main__":
    unittest.main()
