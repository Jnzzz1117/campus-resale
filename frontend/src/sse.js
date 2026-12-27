export function createSseParser(onEvent) {
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let buffer = "";
  let name = "";
  let data = [];

  function readLine(line) {
    if (line === "") {
      const type = name || "message";
      const message = data.length ? data.join("\n") : null;
      name = "";
      data = [];
      if (message !== null) onEvent(type, JSON.parse(message));
      return;
    }
    if (line.startsWith(":")) return;
    const divider = line.indexOf(":");
    const field = divider === -1 ? line : line.slice(0, divider);
    const value = divider === -1 ? "" : line.slice(divider + 1).replace(/^ /, "");
    if (field === "event") name = value;
    if (field === "data") data.push(value);
  }

  function drain(final = false) {
    let start = 0;
    for (let i = 0; i < buffer.length; i++) {
      if (buffer[i] !== "\r" && buffer[i] !== "\n") continue;
      if (!final && buffer[i] === "\r" && i === buffer.length - 1) break;
      readLine(buffer.slice(start, i));
      if (buffer[i] === "\r" && buffer[i + 1] === "\n") i++;
      start = i + 1;
    }
    buffer = buffer.slice(start);
  }

  return {
    push(bytes) {
      buffer += decoder.decode(bytes, { stream: true });
      drain();
    },
    finish() {
      buffer += decoder.decode();
      drain(true);
    },
  };
}
