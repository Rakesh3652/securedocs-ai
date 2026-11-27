// WelcomeScreen.jsx
// Shown before the first question. Clicking an example asks it right away.

const EXAMPLE_QUESTIONS = [
  "How do I prevent SQL injection?",
  "What are the OWASP Top 10?",
  "What is cross-site scripting?",
];

// { onPick } = destructuring the props object: the parent passes onPick={someFunction}
export default function WelcomeScreen({ onPick }) {
  return (
    <div className="flex h-full items-center justify-center">
      <div className="max-w-md text-center">
        <h2 className="text-2xl font-semibold">What do you want to check?</h2>
        <p className="mt-2 text-steel">
          Ask a question about your security documents. Every answer cites the page it came from.
        </p>

        <div className="mt-6 flex flex-col gap-2">
          {EXAMPLE_QUESTIONS.map((question) => (
            <button
              key={question}
              type="button"
              onClick={() => onPick(question)}
              className="rounded-md border border-ink/15 bg-white px-4 py-2 text-left text-sm hover:border-evidence"
            >
              {question}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}