// AssistantMessage.jsx
// One answer: formatted markdown, clickable citation tags, the sources it used, and warnings.

import { useState } from "react";
import Markdown from "react-markdown";
import { AlertTriangle, FileText } from "lucide-react";

/**
 * Turn every "[3]" in the answer into a markdown link "[3](#cite-3)".
 * react-markdown then hands each link to our own "a" component below,
 * where we draw it as a citation button instead of a normal link.
 */
function addCitationLinks(text) {
  return text.replace(/\[(\d+)\]/g, "[$1](#cite-$1)");
}

export default function AssistantMessage({ message }) {
  // Which source number is open right now (null = none). Hooks first, at the very top!
  const [openNumber, setOpenNumber] = useState(null);

  const isStreaming = message.status === "streaming";
  const sources = message.sources ?? [];      // ?? = "if it's null or undefined, use [] instead"
  const warnings = message.warnings ?? [];

  const findSource = (number) => sources.find((s) => s.number === number);
  const openSource = openNumber === null ? null : findSource(openNumber);

  // Click once to open a source, click the same one again to close it.
  function toggleSource(number) {
    setOpenNumber((current) => (current === number ? null : number));
  }

  // Tell react-markdown how to draw links: citation links become buttons, real links open safely.
  const markdownComponents = {
    a: ({ href, children }) => {
      if (href?.startsWith("#cite-")) {
        const number = Number(href.slice("#cite-".length));   // "#cite-3" -> 3
        const exists = Boolean(findSource(number));            // known only after the "done" event
        return (
          <button
            type="button"
            onClick={() => exists && toggleSource(number)}
            title={exists ? "Show this source" : "Source details appear when the answer finishes"}
            className={`mx-0.5 rounded px-1.5 py-0.5 align-baseline text-xs font-semibold ${
              exists
                ? "bg-evidence/15 text-amber-900 hover:bg-evidence/25"
                : "cursor-default bg-ink/5 text-steel"
            }`}
          >
            {number}
          </button>
        );
      }
      // A normal web link: open in a new tab, safely.
      return (
        <a href={href} target="_blank" rel="noopener noreferrer" className="text-ink underline">
          {children}
        </a>
      );
    },
  };

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[85%] rounded-lg border border-ink/10 bg-white px-4 py-3 text-sm">
        {/* ---------- 1. The answer text ---------- */}
        {message.text ? (
          <div className="prose prose-sm max-w-none text-ink prose-p:my-1.5 prose-ul:my-1.5 prose-ol:my-1.5 prose-li:my-0.5 prose-strong:text-ink">
            <Markdown components={markdownComponents}>{addCitationLinks(message.text)}</Markdown>
          </div>
        ) : (
          isStreaming && <p className="text-steel">Searching your documents...</p>
        )}

        {/* Blinking cursor while the answer is still arriving */}
        {isStreaming && message.text && (
          <span
            aria-hidden="true"
            className="inline-block h-4 w-1.5 animate-pulse bg-evidence align-middle motion-reduce:animate-none"
          />
        )}

        {/* ---------- 2 and 3. Sources row + the opened source ---------- */}
        {sources.length > 0 && (
          <div className="mt-3 border-t border-ink/10 pt-3">
            <p className="mb-2 text-xs font-medium text-steel">Sources</p>

            <div className="flex flex-wrap gap-2">
              {sources.map((source) => (
                <button
                  key={source.number}
                  type="button"
                  onClick={() => toggleSource(source.number)}
                  aria-expanded={openNumber === source.number}
                  className={`flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs ${
                    openNumber === source.number
                      ? "border-evidence bg-evidence/10"
                      : "border-ink/15 hover:border-evidence"
                  }`}
                >
                  <span className="font-semibold text-amber-900">{source.number}</span>
                  <span className="text-steel">
                    {source.source}, page {source.page}
                  </span>
                </button>
              ))}
            </div>

            {openSource && (
              <div className="mt-3 rounded-md border border-evidence/40 bg-paper p-3">
                <div className="mb-2 flex items-center gap-2 text-xs text-steel">
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {openSource.source}, page {openSource.page}
                  </span>
                  {openSource.rerank_score !== undefined && (
                    <span className="ml-auto">relevance {openSource.rerank_score.toFixed(2)}</span>
                  )}
                </div>
                <p className="max-h-60 overflow-y-auto whitespace-pre-wrap text-xs leading-relaxed text-ink">
                  {openSource.text}
                </p>
              </div>
            )}
          </div>
        )}

        {/* ---------- 4. Guardrail warnings ---------- */}
        {warnings.length > 0 && (
          <ul className="mt-3 space-y-1.5">
            {warnings.map((warning) => (
              <li
                key={warning}
                className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900"
              >
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{warning}</span>
              </li>
            ))}
          </ul>
        )}

        {/* ---------- Connection or server error ---------- */}
        {message.status === "error" && <p className="mt-2 text-red-700">{message.error}</p>}
      </div>
    </div>
  );
}