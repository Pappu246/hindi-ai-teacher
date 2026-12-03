import path from "node:path";
import { readFile } from "node:fs/promises";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const [, , propsFile, outputFile] = process.argv;
if (!propsFile || !outputFile) {
  throw new Error("Usage: node render.mjs <props.json> <output.mp4>");
}

const inputProps = JSON.parse(await readFile(propsFile, "utf8"));
const entryPoint = path.resolve("src/index.tsx");
const serveUrl = await bundle({ entryPoint, publicDir: path.resolve("public") });
// Container flags: Chromium runs as a non-root user, so the setuid sandbox is
// unavailable and must be disabled; /dev/shm is small in containers.
const chromiumOptions = { flags: { "no-sandbox": true, "disable-dev-shm-usage": true } };
const composition = await selectComposition({
  serveUrl,
  id: "HindiExplainer",
  inputProps,
  chromiumOptions,
  ...(process.env.CHROME_BIN ? { browserExecutable: process.env.CHROME_BIN } : {}),
});

await renderMedia({
  composition,
  serveUrl,
  codec: "h264",
  audioCodec: "aac",
  pixelFormat: "yuv420p",
  outputLocation: path.resolve(outputFile),
  inputProps,
  concurrency: 2,
  logLevel: "info",
  chromiumOptions,
  ...(process.env.CHROME_BIN ? { browserExecutable: process.env.CHROME_BIN } : {}),
});
