import { describe, expect, it } from "vitest";

import { parseAnswerEvent } from "@/lib/sse/events";
import { EventStreamParser, readEvents, type ServerEvent } from "@/lib/sse/parser";

const bytes = (text: string) => new TextEncoder().encode(text);

function parse(chunks: readonly Uint8Array[]): ServerEvent[] {
  const parser = new EventStreamParser();
  return chunks.flatMap((chunk) => parser.push(chunk));
}

const URDU = "[آزمائشی جملہ ﷺ]";

describe("event stream parser", () => {
  it("reads one event", () => {
    expect(parse([bytes('event: status\ndata: {"status":"searching"}\n\n')])).toEqual([{ event: "status", data: '{"status":"searching"}' }]);
  });

  it("gives the same events wherever the bytes are split, even inside an Urdu letter", () => {
    const whole = bytes(`event: token\ndata: {"statement":0,"text":"${URDU}"}\n\nevent: status\r\ndata: x\r\n\r\n`);
    const expected = parse([whole]);
    expect(expected).toHaveLength(2);
    for (let cut = 1; cut < whole.length; cut++) expect(parse([whole.slice(0, cut), whole.slice(cut)])).toEqual(expected);
    expect(parse([...whole].map((byte) => Uint8Array.of(byte)))).toEqual(expected);
    expect(JSON.parse(expected[0]?.data ?? "").text).toBe(URDU);
  });

  it("reads several events from one chunk", () => {
    expect(parse([bytes("event: a\ndata: 1\n\nevent: b\ndata: 2\n\ndata: 3\n\n")])).toEqual([
      { event: "a", data: "1" },
      { event: "b", data: "2" },
      { event: "message", data: "3" },
    ]);
  });

  it("ignores comments and joins data lines", () => {
    expect(parse([bytes(": keep alive\n\nevent: a\n: note\ndata: 1\ndata: 2\n\n")])).toEqual([{ event: "a", data: "1\n2" }]);
  });

  it("does not deliver an event that was cut off", () => {
    expect(parse([bytes("event: a\ndata: 1\n\nevent: b\ndata: 2")])).toEqual([{ event: "a", data: "1" }]);
  });

  it("passes a dropped connection on as an error, after the events that arrived", async () => {
    let sent = false;
    const stream = new ReadableStream<Uint8Array>({
      pull(controller) {
        if (sent) return controller.error(new TypeError("connection lost"));
        sent = true;
        controller.enqueue(bytes("event: a\ndata: 1\n\n"));
      },
    });
    const seen: ServerEvent[] = [];
    await expect(async () => {
      for await (const event of readEvents(stream)) seen.push(event);
    }).rejects.toThrow("connection lost");
    expect(seen).toEqual([{ event: "a", data: "1" }]);
  });
});

describe("answer events", () => {
  it("knows every event of the backend and ignores new ones", () => {
    expect(parseAnswerEvent({ event: "status", data: '{"status":"verifying"}' })).toEqual({ type: "status", status: "verifying" });
    expect(parseAnswerEvent({ event: "token", data: '{"statement":1,"text":"a "}' })).toEqual({ type: "token", statement: 1, text: "a " });
    expect(parseAnswerEvent({ event: "notices", data: '["n"]' })).toEqual({ type: "notices", notices: ["n"] });
    expect(parseAnswerEvent({ event: "hadiths", data: "[]" })).toEqual({ type: "hadiths", hadiths: [] });
    expect(parseAnswerEvent({ event: "error", data: '{"code":"internal_error","message":"m"}' })).toEqual({ type: "error", code: "internal_error" });
    expect(parseAnswerEvent({ event: "something_new", data: "not json" })).toBeNull();
  });
});
