import { reactive } from "vue";
import { createSseParser } from "./sse.js";

export const session = reactive({ user: null, demo: false, categories: {}, conditions: {}, order_hours: 24 });

export function cookie(name) {
  const prefix = name + "=";
  return decodeURIComponent(document.cookie.split("; ").find(part => part.startsWith(prefix))?.slice(prefix.length) || "");
}

function errorText(value) {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(errorText).join(" ");
  if (value && typeof value === "object") return errorText(value.message || value.detail || Object.values(value));
  return "请求未成功，请稍后再试。";
}

export async function api(path, { body, signal } = {}) {
  const headers = new Headers({ Accept: "application/json" });
  if (body !== undefined) {
    headers.set("X-CSRFToken", cookie("csrftoken"));
    if (!(body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
      body = JSON.stringify(body);
    }
  }
  const response = await fetch("/api/v1/" + path, { method: body === undefined ? "GET" : "POST", body, headers, signal });
  const json = await response.json().catch(() => null);
  if (!response.ok) throw new Error(json ? errorText(json) : "请求失败（" + response.status + "）");
  return json;
}

export async function apiStream(path, { body, onEvent, signal } = {}) {
  if (typeof ReadableStream !== "function" || typeof TextDecoder !== "function") return null;
  const headers = new Headers({ Accept: "text/event-stream", "X-CSRFToken": cookie("csrftoken") });
  if (!(body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }
  const response = await fetch("/api/v1/" + path, { method: "POST", signal, body, headers });
  if (response.status !== 200) return null;
  if (!response.headers.get("Content-Type")?.includes("text/event-stream") || !response.body) {
    throw new Error("草稿进度不可读，请在最近草稿中核对结果。");
  }

  let draft = null;
  let finished = null;
  let failure = "";
  const parser = createSseParser((type, data) => {
    if (type === "draft") draft = data;
    if (type === "done") finished = data;
    if (type === "error") failure = data.message;
    onEvent?.(type, data);
  });
  const reader = response.body.getReader();
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      parser.push(value);
    }
    parser.finish();
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  if (failure || !finished?.ok || !Number.isSafeInteger(draft?.id)) {
    throw new Error(failure || "草稿进度中断，请在最近草稿中核对结果。");
  }
  return draft;
}

export async function getSession() {
  Object.assign(session, await api("session/"));
}

export function loginUrl(next) {
  return "/accounts/login/?next=" + encodeURIComponent(next);
}

export function dateLabel(iso) {
  return iso ? new Date(iso).toLocaleString("zh-CN", { hour12: false }) : "";
}
