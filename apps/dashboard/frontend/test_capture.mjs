import test from "node:test";
import assert from "node:assert/strict";
globalThis.sampleRate = 4;
globalThis.AudioWorkletProcessor = class { port = { postMessage: value => this.error = value }; };
let Capture;
globalThis.registerProcessor = (_, cls) => Capture = cls;
await import("./src/nova-home/capture.worklet.js");
function frame(node, samples) {
  const out = new Float32Array(samples.length);
  node.process([[new Float32Array(samples)]], [[out]]);
  return [...out];
}
test("first audio is replayed exactly once then passes through", () => {
  const node = new Capture();
  assert.deepEqual(frame(node, [1,2]), [0,0]);
  node.port.onmessage({data:"connected"});
  assert.deepEqual(frame(node, [3,4]), [1,2]);
  assert.deepEqual(frame(node, [0,0]), [3,4]);
  assert.deepEqual(frame(node, [5,6]), [5,6]);
});
test("cancel clears retained frames and overflow is explicit", () => {
  const node = new Capture();
  frame(node, [1,2]);
  node.port.onmessage({data:"cancel"});
  assert.ok(node.frames.every(n => n === 0));
  assert.deepEqual(frame(node,[3,4]),[0,0]);
  const slow = new Capture();
  frame(slow, Array(17).fill(1));
  assert.equal(slow.error,"overflow");
});
