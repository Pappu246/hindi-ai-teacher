// Test-only Remotion boundary doubles. The actual render.mjs entrypoint runs.
export async function resolve(specifier, context, nextResolve) {
  const source = specifier === '@remotion/bundler'
    ? 'export async function bundle() { return "http://fixture.invalid"; }'
    : specifier === '@remotion/renderer'
      ? `import assert from 'node:assert/strict';
         const check = options => assert.equal(options.browserExecutable, process.env.CHROME_BIN || undefined);
         export async function selectComposition(options) { check(options); return {id:'HindiExplainer'}; }
         export async function renderMedia(options) { check(options); }`
      : null;
  return source === null ? nextResolve(specifier, context)
    : {url: 'data:text/javascript,' + encodeURIComponent(source), shortCircuit: true};
}
