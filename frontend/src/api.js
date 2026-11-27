// api.js
// Job of this file: talk to the FastAPI backend. Components call these functions
// and never deal with URLs, headers, or stream parsing themselves.

// Where the backend is. In Docker we build with VITE_API_URL="/api"; locally the default is used.
export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/**
 * Ask a question and receive the answer piece by piece.
 * Instead of returning the answer, it calls our "handler" functions as events arrive:
 *   onToken(text)   for every small piece of text
 *   onDone(data)    once at the end, with { sources, warnings }
 *   onError(msg)    if anything goes wrong, with a message for the user
 */
export async function streamQuestion(question, { onToken, onDone, onError }) {
  let response;

  // ---------- 1. Send the request ----------
  try {
    response = await fetch(`${API_URL}/ask/stream`, {
      method: "POST",                                   // our endpoint is POST
      headers: { "Content-Type": "application/json" },  // tell the server: the body is JSON
      body: JSON.stringify({ question }),               // turn { question: "..." } into JSON text
    });
  } catch {
    // fetch itself fails when the server can't be reached at all (backend not running).
    onError("Can't reach the server. Check that the backend is running.");
    return;
  }

  // ---------- 2. Check the status code ----------
  if (!response.ok) {   // .ok is true for status codes 200 to 299
        if (response.status === 429) {
      onError("Too many questions. Wait a minute and try again.");
    } else if (response.status === 422) {
      onError(`The server returned an error (${response.status}). Try again.`);
    return;
  }
}

  // ---------- 3. Read the stream piece by piece ----------
  const reader = response.body.getReader();   // a reader that gives us the body in chunks
  const decoder = new TextDecoder();          // turns raw bytes into text
  let buffer = "";                            // holds text that hasn't formed a complete event yet

  try {
    while (true) {
      const { value, done } = await reader.read();   // wait for the next chunk of bytes
      if (done) break;                               // the server closed the stream: we're finished

      buffer += decoder.decode(value, { stream: true });   // add the new text to the buffer

      // An SSE event always ends with a blank line ("\n\n").
      // Process every complete event in the buffer; keep any unfinished part for later.
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const rawEvent = buffer.slice(0, boundary);   // one complete event
        buffer = buffer.slice(boundary + 2);          // remove it (and the "\n\n") from the buffer
        handleEvent(rawEvent, { onToken, onDone, onError });
        boundary = buffer.indexOf("\n\n");            // look for the next complete event
      }
    }
  } catch {
    // The connection broke in the middle (server stopped, Wi-Fi dropped...).
    onError("The connection dropped before the answer finished. Try again.");
  }
}

/** Turn one raw SSE event like "event: token\ndata: {...}" into a handler call. */
function handleEvent(rawEvent, { onToken, onDone, onError }) {
  let eventName = "message";   // SSE's default name if no "event:" line is present
  let dataText = "";

  for (const line of rawEvent.split("\n")) {
    if (line.startsWith("event: ")) {
      eventName = line.slice("event: ".length);    // keep what comes after "event: "
    } else if (line.startsWith("data: ")) {
      dataText += line.slice("data: ".length);     // keep what comes after "data: "
    }
  }

  if (!dataText) return;              // an event with no data: nothing to do
  const data = JSON.parse(dataText);  // JSON text -> JavaScript object

  if (eventName === "token") onToken(data.text);
  else if (eventName === "done") onDone(data);
  else if (eventName === "error") onError(data.message);
}

// ---------------- Documents (normal, non-streaming requests) ----------------

/** Turn a failed response into a readable message, using FastAPI's "detail" field if present. */
async function readError(response) {
  try {
    const body = await response.json();
    // FastAPI sends { "detail": "..." } for our HTTPExceptions.
    // For validation errors (422) "detail" is a list, so we only use it when it's text.
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // The body wasn't JSON. Fall through to the generic message.
  }
  return `Request failed (${response.status}).`;
}

/** Shared helper: send a request, turn any failure into an Error with a clear message. */
async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new Error("Can't reach the server. Check that the backend is running.");
  }
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return response.json();
}

/** GET /documents -> [{ source, chunks, pages }, ...] */
export function fetchDocuments() {
  return request("/documents");
}

/** POST /documents with the PDF file and the admin key -> { source, pages, chunks } */
export function uploadDocument(file, adminKey) {
  const form = new FormData();
  form.append("file", file);
  return request("/documents", {
    method: "POST",
    body: form,
    headers: { "X-Admin-Token": adminKey },   // NEW: the key travels in a header, not in the URL
  });
}

/** DELETE /documents/{source} with the admin key -> { deleted, chunks_removed } */
export function deleteDocument(source, adminKey) {
  return request(`/documents/${encodeURIComponent(source)}`, {
    method: "DELETE",
    headers: { "X-Admin-Token": adminKey },
  });
}