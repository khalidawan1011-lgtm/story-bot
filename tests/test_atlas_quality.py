"""Atlas Novera quality gates (growth brief, 2026-12-09): title check, map
thumbnail subject, and map-channel metadata. No network, no AI calls.

Run:  .venv\\Scripts\\python.exe -m unittest discover -s tests -v
Fixtures in tests/fixtures/atlas_*.json are three live uploads (narration as
published) with a short summary of their Wikipedia source.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import title_check  # noqa: E402
from src.models import Lesson, Scene  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"atlas_{name}.json").read_text(encoding="utf-8"))


def atlas_channel() -> SimpleNamespace:
    channel = json.loads((ROOT / "channels.json").read_text(encoding="utf-8"))
    rows = channel["channels"] if isinstance(channel, dict) else channel
    row = next(r for r in rows if r.get("id") == "atlas_novera")
    return SimpleNamespace(**{**row, "keywords": tuple(row.get("keywords") or ())})


def lesson_from(fx: dict, title: str) -> Lesson:
    scenes = [Scene(label=f"Part {n}", line=line, image="") for n, line in enumerate(fx["lines"], 1)]
    return Lesson(topic_key="t", title=title, category="history", intro="", outro="", scenes=scenes)


class TitleCheck(unittest.TestCase):
    def test_live_titles_are_caught(self):
        for name in ("transnistria", "rome_410", "british_grid"):
            fx = fixture(name)
            issues = title_check.problems(fx["live_title"], fx["source_title"], fx["source_text"], fx["lines"])
            self.assertTrue(issues, f"{name}: live title should fail: {fx['live_title']}")
            for claim in fx["expect"].get("claims", []):
                self.assertTrue(any(claim in issue for issue in issues), f"{name}: {claim} not flagged: {issues}")

    def test_brief_titles_pass(self):
        suggested = {
            "transnistria": "Why Transnistria Broke Away From Moldova",
            "rome_410": "How the Visigoths Captured Rome in 410 AD",
            "british_grid": "How Britain's National Grid Maps Every Location",
        }
        for name, title in suggested.items():
            fx = fixture(name)
            self.assertEqual(title_check.problems(title, fx["source_title"], fx["source_text"], fx["lines"]), [],
                             f"{name}: {title}")

    def test_fix_without_ai_names_the_subject_and_drops_claims(self):
        for name in ("transnistria", "rome_410", "british_grid"):
            fx = fixture(name)
            fixed, issues = title_check.fix_title(fx["live_title"], fx["source_title"], fx["source_text"], fx["lines"])
            self.assertTrue(issues)
            self.assertEqual(title_check.problems(fixed, fx["source_title"], fx["source_text"], fx["lines"]), [],
                             f"{name}: fallback still fails: {fixed}")
            for word in fx["expect"].get("must_name", []):
                self.assertIn(word.lower(), fixed.lower())

    def test_ai_title_used_only_when_it_passes(self):
        fx = fixture("transnistria")
        bad = title_check.fix_title(fx["live_title"], fx["source_title"], fx["source_text"], fx["lines"],
                                    ask=lambda _p: {"title": "Why Finland Broke Away"})[0]
        self.assertNotIn("Finland", bad)
        good = title_check.fix_title(fx["live_title"], fx["source_title"], fx["source_text"], fx["lines"],
                                     ask=lambda _p: {"title": "Why Transnistria Broke Away From Moldova"})[0]
        self.assertEqual(good, "Why Transnistria Broke Away From Moldova")

    def test_supported_claim_is_allowed(self):
        fx = fixture("rome_410")
        self.assertEqual(title_check.unsupported_claims("Rome's First Fall in 800 Years", fx["source_text"]), [])
        self.assertEqual(title_check.unsupported_claims("The Bloodless Fall of Rome", fx["source_text"]),
                         ["bloodless"])

    def test_jumbled_timeline_is_counted(self):
        fx = fixture("transnistria")
        self.assertGreaterEqual(title_check.years_out_of_order(fx["lines"]), fx["expect"]["timeline_jumps_min"])
        self.assertEqual(title_check.years_out_of_order(["In 1990 a.", "In 1991 b.", "In 1992 c."]), 0)

    def test_entities(self):
        names = title_check.entities(" ".join(fixture("transnistria")["lines"]))
        self.assertIn("Tiraspol", names)
        self.assertNotIn("Fighting", names)
        self.assertNotIn("On", " ".join(names).split())


class MapThumbnail(unittest.TestCase):
    def test_headline_must_name_the_video_subject(self):
        from src.map_thumbnail import _same_subject

        subjects = ["Transnistria War", "Transnistria", "Moldova"]
        self.assertFalse(_same_subject("Why Did *Finland* Break Away?", subjects))
        self.assertTrue(_same_subject("Why *Transnistria* Broke Away", subjects))
        self.assertTrue(_same_subject("anything", []))


class MapMetadata(unittest.TestCase):
    def setUp(self):
        self.channel = atlas_channel()

    def meta(self, name: str, title: str) -> dict:
        from src.seo import build_metadata

        return build_metadata(lesson_from(fixture(name), title), self.channel, content_type="short")

    def test_no_template_fragments(self):
        for name, title in (("transnistria", "Why Transnistria Broke Away From Moldova"),
                            ("rome_410", "How the Visigoths Captured Rome in 410 AD"),
                            ("british_grid", "How Britain's National Grid Maps Every Location")):
            meta = self.meta(name, title)
            text = meta["description"]
            self.assertNotIn("Part 1", text)
            self.assertNotIn("Topics covered", text)
            self.assertNotIn("which part hit hardest", text)
            self.assertNotIn("#history animation", text)
            self.assertLessEqual(len(text), 1200, f"{name}: description is not concise")
            for junk in ("single drop", "captured without", "without single", "day rome", "world war battle maps"):
                self.assertNotIn(junk, meta["tags"], f"{name}: {junk}")
            self.assertTrue(meta["title"].startswith(title))

    def test_tags_name_the_places(self):
        tags = self.meta("transnistria", "Why Transnistria Broke Away From Moldova")["tags"]
        self.assertIn("tiraspol", tags)
        tags = self.meta("rome_410", "How the Visigoths Captured Rome in 410 AD")["tags"]
        self.assertTrue({"alaric", "visigoths", "rome"} & set(tags))

    def test_other_channels_keep_their_metadata(self):
        from src.seo import _real_labels

        self.assertEqual(_real_labels(["Part 1", "Scene 2", "The Siege", "Chapter 3"]), ["The Siege"])


if __name__ == "__main__":
    unittest.main()
