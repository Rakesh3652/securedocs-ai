// ChatArea.jsx
// The live chat: holds the messages, sends questions, and updates answers as they stream.

import { useEffect, useRef, useState } from "react";
import { Loader2, SendHorizontal } from "lucide-react";
import { streamQuestion } from "../api";            // "../" = go up one folder (from components/ to src/)
import WelcomeScreen from "./WelcomeScreen";
import MessageBubble from "./MessageBubble";

export default function ChatArea() {
  // ---------- State: what this component remembers ----------
  const [messages, setMessages] = useState([]);       // every message in the conversation
  const [input, setInput] = useState("");             // what's currently typed in the box
  const [isStreaming, setIsStreaming] = useState(false); // is an answer arriving right now?

  const bottomRef = useRef(null);   // will point at an invisible element below the last message

  // ---------- Auto-scroll: after every change to messages, scroll to the bottom ----------
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  // ---------- Helper: change only the LAST message (the answer being streamed) ----------
  function updateLastMessage(makeChanges) {
    setMessages((previous) => {
      const copy = [...previous];                       // a new array (never change state directly)
      const last = copy[copy.length - 1];
      copy[copy.length - 1] = { ...last, ...makeChanges(last) };   // new object = old fields + changes
      return copy;
    });
  }

  // ---------- Send a question (from the box OR from an example button) ----------
  async function sendQuestion(text) {
    const question = text.trim();
    if (!question || isStreaming) return;   // ignore empty questions, and only one answer at a time

    setInput("");               // clear the box
    setIsStreaming(true);

    // Add the question AND an empty answer that will fill up as tokens arrive.
    setMessages((previous) => [
      ...previous,
      { role: "user", text: question },
      { role: "assistant", text: "", sources: [], warnings: [], status: "streaming" },
    ]);

    await streamQuestion(question, {
      onToken: (piece) =>
        updateLastMessage((last) => ({ text: last.text + piece })),
            onDone: (data) =>
        updateLastMessage((last) => ({
          text: data.answer ?? last.text,   // NEW: replace the streamed text with the fully checked answer
          sources: data.sources,
          warnings: data.warnings,
          status: "done",
        })),
      onError: (errorMessage) =>
        updateLastMessage(() => ({ status: "error", error: errorMessage })),
    });

    // Safety net: if the stream ended WITHOUT a "done" or "error" event, don't leave it "streaming" forever.
    updateLastMessage((last) =>
      last.status === "streaming"
        ? { status: "error", error: "The answer stopped early. Try again." }
        : {}
    );

    setIsStreaming(false);
  }

  // ---------- Keyboard: Enter sends, Shift+Enter makes a new line ----------
  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();      // stop the textarea from adding a new line
      sendQuestion(input);
    }
  }

  return (
    <main className="flex min-w-0 flex-1 flex-col">
      {/* ---------- Header ---------- */}
      <header className="border-b border-ink/10 bg-white px-6 py-4">
        <h1 className="text-base font-semibold">Ask your documents</h1>
        <p className="text-sm text-steel">
          Answers come only from your uploaded PDFs, with sources.
        </p>
      </header>

      {/* ---------- Messages (or the welcome screen if there are none yet) ---------- */}
      <div className="flex-1 overflow-y-auto px-6 py-6">
        {messages.length === 0 ? (
          <WelcomeScreen onPick={sendQuestion} />
        ) : (
          <div className="mx-auto flex max-w-3xl flex-col gap-4">
            {messages.map((message, index) => (
              <MessageBubble key={index} message={message} />
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* ---------- Question box ---------- */}
      <div className="border-t border-ink/10 bg-white p-4">
        <div className="mx-auto flex max-w-3xl items-end gap-2">
          <textarea
            rows={1}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about injection, XSS, access control..."
            className="max-h-40 flex-1 resize-none rounded-md border border-ink/20 px-3 py-2 text-sm focus:border-evidence focus:outline-none focus:ring-2 focus:ring-evidence/30"
          />
          <button
            type="button"
            onClick={() => sendQuestion(input)}
            aria-label={isStreaming ? "Answer in progress" : "Send question"}
            className="rounded-md bg-ink p-2.5 text-white hover:bg-ink-soft"
          >
            {isStreaming ? (
              <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
            ) : (
              <SendHorizontal className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>
    </main>
  );
}