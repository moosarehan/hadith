export interface ServerEvent {
  event: string;
  data: string;
}

/**
 * Reads a server-sent event stream from raw bytes. Bytes may be split anywhere, even inside one
 * Urdu letter or between the two characters of a line ending, and one chunk may hold many events.
 */
export class EventStreamParser {
  private readonly decoder = new TextDecoder("utf-8");
  private text = "";
  private event = "";
  private data: string[] = [];
  private afterCarriageReturn = false;

  push(chunk: Uint8Array): ServerEvent[] {
    return this.read(this.decoder.decode(chunk, { stream: true }));
  }

  private read(added: string): ServerEvent[] {
    const events: ServerEvent[] = [];
    this.text += added;
    if (this.afterCarriageReturn && this.text !== "") {
      if (this.text.startsWith("\n")) this.text = this.text.slice(1);
      this.afterCarriageReturn = false;
    }
    for (;;) {
      const end = this.text.search(/[\r\n]/);
      if (end === -1) return events;
      const line = this.text.slice(0, end);
      let next = end + 1;
      if (this.text[end] === "\r") {
        if (next === this.text.length) this.afterCarriageReturn = true;
        else if (this.text[next] === "\n") next++;
      }
      this.text = this.text.slice(next);
      const event = this.readLine(line);
      if (event) events.push(event);
    }
  }

  private readLine(line: string): ServerEvent | null {
    if (line === "") {
      const event = this.data.length > 0 ? { event: this.event || "message", data: this.data.join("\n") } : null;
      this.event = "";
      this.data = [];
      return event;
    }
    const colon = line.indexOf(":");
    // A line that starts with a colon is a comment.
    if (colon === 0) return null;
    const field = colon === -1 ? line : line.slice(0, colon);
    const value = colon === -1 ? "" : line.slice(colon + 1).replace(/^ /, "");
    if (field === "event") this.event = value;
    else if (field === "data") this.data.push(value);
    return null;
  }
}

export async function* readEvents(stream: ReadableStream<Uint8Array>): AsyncGenerator<ServerEvent> {
  const reader = stream.getReader();
  const parser = new EventStreamParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      yield* parser.push(value);
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}
