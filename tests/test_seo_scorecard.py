"""SEO Expert scorecard (src/seo_scorecard.py): measured checks, no network.

Run:  .venv\\Scripts\\python.exe -m unittest discover -s tests -v
tests/fixtures/seo_uploads_atlas.json holds six Atlas Novera uploads as they
were live on 2026-12-09 (before the metadata fix).
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from src import seo_scorecard as sc  # noqa: E402
from test_atlas_quality import atlas_channel, fixture, lesson_from  # noqa: E402


def live_uploads() -> list[dict]:
    return json.loads((ROOT / "tests" / "fixtures" / "seo_uploads_atlas.json").read_text(encoding="utf-8"))


def failed(row: dict) -> set[str]:
    return {f["check"] for f in row["fails"]}


class Points(unittest.TestCase):
    def test_points_add_up_to_100(self):
        self.assertEqual(sum(p for p, _ in sc.CHECKS.values()), 100)


class LiveUploads(unittest.TestCase):
    def setUp(self):
        self.channel = atlas_channel()
        self.card = sc.audit(self.channel, live_uploads())
        self.rows = {r["id"]: r for r in self.card["videos"]}

    def test_template_blocks_found(self):
        for row in self.card["videos"]:
            self.assertIn("desc_no_template", failed(row), row["title"])
        self.assertIn("desc_no_part_list", failed(self.rows["0OQwAlNMaSo"]))
        # A sign-off line under every video is a footer, not copied content.
        self.assertFalse(any("subscribe" in b.lower() for b in self.card["repeated_blocks"]))

    def test_copied_story_paragraph_found(self):
        block = "This channel explains the history of every border on the planet with animated maps daily."
        videos = [{**v, "description": f"{block}\n\n{v['description']}"} for v in live_uploads()]
        self.assertIn(block, sc.repeated_paragraphs(videos))
        row = sc.check_video(videos[0], self.channel, repeated=sc.repeated_paragraphs(videos))
        self.assertIn("unique_text", failed(row))

    def test_vague_title_found(self):
        self.assertIn("title_subject", failed(self.rows["1PbSs4h-Uts"]))  # The Frozen Breakaway
        self.assertNotIn("title_subject", failed(self.rows["2X94J_Oc-5M"]))  # names Rome

    def test_claims_without_source_and_with_source(self):
        self.assertIn("title_claims", failed(self.rows["0OQwAlNMaSo"]))
        rome = fixture("rome_410")
        video = next(v for v in live_uploads() if v["id"] == "0OQwAlNMaSo")
        row = sc.check_video(video, self.channel, source_text=rome["source_text"])
        self.assertIn("title_claims", failed(row), "the sack source does not back 'drop of blood'")

    def test_fragment_tags_found(self):
        detail = next(f["detail"] for f in self.rows["0OQwAlNMaSo"]["fails"] if f["check"] == "tags_no_fragments")
        self.assertIn("captured without", detail)

    def test_broken_hashtag_found(self):
        self.assertIn("desc_hashtags", failed(self.rows["0OQwAlNMaSo"]))

    def test_score_and_age_stats(self):
        self.assertLess(self.card["score"], 70)
        for row in self.card["videos"]:
            self.assertIn("views_per_day", row)
            self.assertEqual(row["cohort"], sc.cohort(row["age_days"]))
        self.assertTrue(any(r["outlier"] for r in self.card["videos"]))
        self.assertIn("Measured SEO score", sc.prompt_block(self.card))


class NewPipelineOutput(unittest.TestCase):
    """What the fixed map SEO (seo._map_metadata) writes must score high."""

    def test_new_metadata_scores_high(self):
        from src.seo import build_metadata

        channel = atlas_channel()
        for name, title in (("transnistria", "Why Transnistria Broke Away From Moldova"),
                            ("british_grid", "How Britain's National Grid Maps Every Location")):
            fx = fixture(name)
            meta = build_metadata(lesson_from(fx, title), channel)
            row = sc.check_video({"id": name, "title": meta["title"], "description": meta["description"],
                                  "tags": meta["tags"]}, channel, source_text=fx["source_text"])
            self.assertGreaterEqual(row["score"], 85, f"{name}: {row['fails']}")


class KeywordsAndOtherChannels(unittest.TestCase):
    def test_unsupported_keywords(self):
        channel = SimpleNamespace(genre="history animation", keywords=("world war battle maps", "inca empire"))
        videos = [{"title": f"Video {i} about the Inca Empire", "description": "The Inca Empire ruled Peru."}
                  for i in range(5)]
        self.assertEqual(sc.unsupported_keywords(channel, videos), ["world war battle maps"])
        self.assertEqual(sc.unsupported_keywords(channel, videos[:3]), [], "too few videos to judge")

    def test_plain_channel_uses_word_overlap(self):
        channel = SimpleNamespace(genre="animal facts", keywords=())
        good = {"title": "Why Cats Purr When They Are Happy",
                "description": "Cats purr for many reasons. Scientists found the purr helps cats heal.\n\n#cats #animals",
                "tags": ["cats", "why cats purr", "cat facts", "animal facts", "purring"]}
        row = sc.check_video(good, channel)
        self.assertNotIn("title_subject", failed(row))
        self.assertNotIn("desc_opening", failed(row))


if __name__ == "__main__":
    unittest.main()
