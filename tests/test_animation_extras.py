import os
import unittest
from pathlib import Path
from types import SimpleNamespace

from src import gpu_animation as gpu
from src.lipsync import parse_cues
from src.why3d_video import clean_diagram, space_diagrams


class LipsyncTests(unittest.TestCase):
    def test_rests_are_dropped(self):
        data = {"mouthCues": [{"start": 0, "end": 0.2, "value": "X"}, {"start": 0.2, "end": 0.35, "value": "D"},
                              {"start": 0.35, "end": 0.5, "value": "E"}]}
        self.assertEqual(parse_cues(data), [[0.2, 0.35, "D"], [0.35, 0.5, "E"]])


class DiagramTests(unittest.TestCase):
    def test_clean(self):
        self.assertIsNone(clean_diagram({"kind": "spiral", "labels": ["a", "b"]}))
        self.assertIsNone(clean_diagram({"kind": "steps", "labels": ["only one"]}))
        got = clean_diagram({"kind": "Steps", "title": "How it's made!!", "labels": ["Melt <b>", "Press", "Cool", "Ship", "Sell"]})
        self.assertEqual(got, {"kind": "steps", "title": "How it's made", "labels": ["Melt b", "Press", "Cool", "Ship"]})

    def test_spacing(self):
        beats = [{"scene": {"diagram": {"kind": "steps"}}} for _ in range(12)]
        space_diagrams(beats)
        self.assertEqual([i for i, b in enumerate(beats) if b["scene"]["diagram"]], [1, 5, 9])


class GpuTests(unittest.TestCase):
    def tearDown(self):
        for key in ("ENABLE_GPU_ANIMATION", "GPU_ANIMATION_CHANNELS", "GPU_ANIMATION_SCENES"):
            os.environ.pop(key, None)

    def test_off_by_default(self):
        self.assertFalse(gpu.wanted(SimpleNamespace(id="crime"), 1))
        self.assertIsNone(gpu.scene_clip(None, Path("scene_01.mp4"), Path("."), SimpleNamespace(id="crime"), "short"))

    def test_channels_and_scenes(self):
        os.environ.update(ENABLE_GPU_ANIMATION="true", GPU_ANIMATION_CHANNELS="crime", GPU_ANIMATION_SCENES="2")
        ch = SimpleNamespace(id="crime")
        self.assertTrue(gpu.wanted(ch, 2))
        self.assertFalse(gpu.wanted(ch, 3))
        self.assertFalse(gpu.wanted(SimpleNamespace(id="love"), 1))

    def test_fill(self):
        graph = {"1": {"inputs": {"image": "{{IMAGE}}", "seed": "{{SEED}}", "text": "A {{PROMPT}} scene"}}}
        got = gpu.fill(graph, {"IMAGE": "x.png", "SEED": 7, "PROMPT": "calm"})
        self.assertEqual(got, {"1": {"inputs": {"image": "x.png", "seed": 7, "text": "A calm scene"}}})


if __name__ == "__main__":
    unittest.main()
