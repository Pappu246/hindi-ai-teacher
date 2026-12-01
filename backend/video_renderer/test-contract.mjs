// Composition math only: this does not invoke Chromium or produce a video.
import assert from 'node:assert/strict';
import {calculateVideoMetadata} from './.cache/Video.js';
for (const [count, frames] of [[1, 1], [15, 900], [1000, 108000]]) {
  const props = {fps: 30, scenes: Array.from({length: count}, () => ({durationInFrames: frames}))};
  const metadata = calculateVideoMetadata({props});
  assert.equal(metadata.durationInFrames, count * frames);
  assert.equal(metadata.fps, 30);
}
console.log('3 dynamic composition contracts passed (no media rendered)');
