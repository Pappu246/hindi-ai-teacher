// Regression boundary test, not media generation. Real rendering is a separate artifact check.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtemp, writeFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
const directory = await mkdtemp(path.join(tmpdir(), 'hat-browser-test-'));
try {
  const props = path.join(directory, 'props.json');
  await writeFile(props, '{}');
  for (const browser of ['/configured/browser/chromium', '']) {
    const env = {...process.env};
    if (browser) env.CHROME_BIN = browser; else delete env.CHROME_BIN;
    const entrypoint = process.env.TEST_RENDER_ENTRY || 'render.mjs';
    const result = spawnSync(process.execPath,
      ['--experimental-loader', './tests/browser-loader.mjs', entrypoint, props, path.join(directory, 'output.mp4')],
      {encoding:'utf8', env});
    assert.equal(result.status, 0, result.stderr);
  }
  console.log('2 configured/default browser propagation contracts passed (Remotion mocked)');
} finally {
  await rm(directory, {recursive:true, force:true});
}
