// Mouth shapes from Rhubarb Lip Sync (src/lipsync.py): [start, end, shape] in
// seconds of the whole video. X (rest) is never sent.
//   A closed  B slightly open  C open  D wide open  E rounded  F puckered
//   G teeth on lip  H tongue up
export type MouthCue = [number, number, string];

export const MOUTH_OPEN: Record<string, number> = {
  A: 0.0, B: 0.3, C: 0.6, D: 1.0, E: 0.55, F: 0.25, G: 0.2, H: 0.5,
};

export const ROUNDED = new Set(["E", "F"]);

// The shape at `t`, or null when nothing is being said (or there are no cues).
export function mouthAt(cues: MouthCue[] | undefined, t: number): string | null {
  if (!cues || !cues.length) return null;
  let lo = 0;
  let hi = cues.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const [a, b, shape] = cues[mid];
    if (t < a) hi = mid - 1;
    else if (t >= b) lo = mid + 1;
    else return shape;
  }
  return null;
}
