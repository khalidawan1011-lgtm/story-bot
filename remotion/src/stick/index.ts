// Stick-figure explainer videos (src/stick_video.py). A separate entry point,
// so the other compositions are untouched.
import { registerRoot } from "remotion";
import { StickRoot } from "./StickStory";

registerRoot(StickRoot);
