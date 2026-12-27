import assert from "node:assert/strict";
import test from "node:test";
import { createSseParser } from "../src/sse.js";

const utf8 = new TextEncoder();
function probe() {
  const events = [];
  const parser = createSseParser((event, data) => events.push({ event, data }));
  return { events, parser };
}

test("accepts UTF-8 character splits and CRLF at all one-byte boundaries", () => {
  const { events, parser } = probe();
  for (const byte of utf8.encode('event: stage\r\ndata: {"detail":"商品已识别"}\r\n\r\n')) {
    parser.push(Uint8Array.of(byte));
  }
  parser.finish();
  assert.deepEqual(events, [{ event: "stage", data: { detail: "商品已识别" } }]);
});

test("ignores comments and joins multiple data lines before parsing JSON", () => {
  const { events, parser } = probe();
  parser.push(utf8.encode(': ping\n\nignored: value\nevent: draft\ndata: {\ndata:  "id": 13}\n\n'));
  assert.deepEqual(events, [{ event: "draft", data: { id: 13 } }]);
});

test("dispatches separate events in order and resets the event name", () => {
  const { events, parser } = probe();
  parser.push(utf8.encode('event: tool\ndata: {"ok":true}\n\ndata: {"ok":false}\n\n'));
  assert.deepEqual(events, [
    { event: "tool", data: { ok: true } },
    { event: "message", data: { ok: false } },
  ]);
});

test("does not dispatch a truncated done frame", () => {
  const { events, parser } = probe();
  parser.push(utf8.encode('event: done\ndata: {"ok":true}\n'));
  parser.finish();
  assert.deepEqual(events, []);
});

test("surfaces invalid JSON instead of marking the stream complete", () => {
  const { parser } = probe();
  assert.throws(() => parser.push(utf8.encode("event: draft\ndata: invalid\n\n")), SyntaxError);
});
