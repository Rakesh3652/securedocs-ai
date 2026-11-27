// MessageBubble.jsx
// Draws one message: the user's question (here) or an answer (AssistantMessage).

import AssistantMessage from "./AssistantMessage";

export default function MessageBubble({ message }) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] whitespace-pre-wrap rounded-lg bg-ink px-4 py-2.5 text-sm text-white">
          {message.text}
        </div>
      </div>
    );
  }
  return <AssistantMessage message={message} />;
}