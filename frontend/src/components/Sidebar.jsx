// Sidebar.jsx
// The dark left panel: app name, REAL document list from the backend, upload, and delete.

import { useEffect, useRef, useState } from "react";
import { FileText, Loader2, ShieldCheck, Trash2, Upload } from "lucide-react";
import { deleteDocument, fetchDocuments, uploadDocument } from "../api";

const MAX_UPLOAD_MB = 20;   // must match MAX_UPLOAD_BYTES in the backend

// Text color for each kind of status message (green = worked, red = failed, faded white = in progress)
const STATUS_STYLES = {
  info: "text-white/70",
  success: "text-emerald-300",
  error: "text-red-300",
};

export default function Sidebar() {
  const [adminKey, setAdminKey] = useState("");   // kept only in memory: gone when the page reloads
  const [documents, setDocuments] = useState([]);
  const [status, setStatus] = useState(null);     // e.g. { type: "error", text: "..." } or null
  const [isBusy, setIsBusy] = useState(false);    // true while uploading or deleting
  const fileInputRef = useRef(null);              // points at the hidden file picker

  // Ask the backend for the current documents and save them in state.
  async function loadDocuments() {
    try {
      setDocuments(await fetchDocuments());
    } catch (error) {
      setStatus({ type: "error", text: error.message });
    }
  }

  // Load the list once, when the sidebar first appears. The empty [] means "only once".
  useEffect(() => {
    loadDocuments();
  }, []);

  // Runs after the user picks a file in the file picker.
  async function handleFileChosen(event) {
    const file = event.target.files[0];   // the picker gives a list; we allow only one file
    event.target.value = "";              // reset, so choosing the same file again still triggers this
      if (!adminKey) {
      setStatus({ type: "error", text: "Enter the admin key to upload documents." });
      return;
    }
    if (!file) return;                    // the user pressed Cancel

    // Quick check in the browser so users don't wait for a big upload to fail.
    // This is only for convenience: the backend still enforces the real limit,
    // because anyone can bypass browser checks.
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
      setStatus({ type: "error", text: `That file is over ${MAX_UPLOAD_MB} MB. Choose a smaller PDF.` });
      return;
    }

    setIsBusy(true);
    setStatus({ type: "info", text: `Reading ${file.name}. This can take a minute.` });
    try {
            const result = await uploadDocument(file, adminKey);
      setStatus({
        type: "success",
        text: `Added ${result.source}: ${result.pages} pages, ${result.chunks} chunks.`,
      });
      await loadDocuments();              // refresh the list so the new file appears
    } catch (error) {
      setStatus({ type: "error", text: error.message });
    } finally {
      setIsBusy(false);                   // "finally" runs whether it worked or failed
    }
  }

  async function handleDelete(source) {
    const confirmed = window.confirm(`Remove ${source}? Answers will stop using it.`);
    if (!confirmed) return;

    setIsBusy(true);
    try {
      await deleteDocument(source, adminKey);
      setStatus({ type: "success", text: `Removed ${source}.` });
      await loadDocuments();
    } catch (error) {
      setStatus({ type: "error", text: error.message });
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <aside className="flex w-72 shrink-0 flex-col bg-ink text-white">
      {/* ---------- App name ---------- */}
      <div className="flex items-center gap-2 px-5 py-5">
        <ShieldCheck className="h-6 w-6 text-evidence" aria-hidden="true" />
        <span className="text-lg font-semibold">SecureDocs AI</span>
      </div>

      {/* ---------- Document list ---------- */}
      <div className="flex-1 overflow-y-auto px-3">
        <h2 className="px-2 pb-2 text-sm font-medium text-white/60">Your documents</h2>

        {documents.length === 0 ? (
          <p className="px-2 text-sm text-white/50">
            No documents yet. Upload a PDF to start asking questions.
          </p>
        ) : (
          <ul className="space-y-1">
            {documents.map((doc) => (
              <li
                key={doc.source}
                className="group flex items-center gap-3 rounded-md px-2 py-2 hover:bg-ink-soft"
              >
                <FileText className="h-4 w-4 shrink-0 text-white/60" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm">{doc.source}</p>
                  <p className="text-xs text-white/50">
                    {doc.pages} pages, {doc.chunks} chunks
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(doc.source)}
                  aria-label={`Remove ${doc.source}`}
                  className="rounded p-1 text-white/60 opacity-0 hover:bg-white/10 hover:text-white focus:opacity-100 group-hover:opacity-100"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* ---------- Status message + upload button ---------- */}
      <div className="border-t border-white/10 p-4">
              <label htmlFor="admin-key" className="mb-1 block text-xs text-white/60">
          Admin key (needed to upload or remove)
        </label>
        <input
          id="admin-key"
          type="password"
          autoComplete="off"
          value={adminKey}
          onChange={(event) => setAdminKey(event.target.value)}
          placeholder="Paste your admin key"
          className="mb-3 w-full rounded-md border border-white/15 bg-white/5 px-3 py-1.5 text-sm text-white placeholder:text-white/30 focus:border-evidence focus:outline-none focus:ring-2 focus:ring-evidence/30"
        />
        {status && (
          <p role="status" className={`mb-3 text-xs ${STATUS_STYLES[status.type]}`}>
            {status.text}
          </p>
        )}

        {/* The real file picker is hidden; our nicer button "clicks" it for us. */}
        <input
          ref={fileInputRef}
          type="file"
          accept="application/pdf,.pdf"
          onChange={handleFileChosen}
          className="hidden"
        />

        <button
          type="button"
          onClick={() => !isBusy && fileInputRef.current?.click()}
          className="flex w-full items-center justify-center gap-2 rounded-md bg-white/10 px-3 py-2 text-sm font-medium hover:bg-white/20"
        >
          {isBusy ? (
            <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
          ) : (
            <Upload className="h-4 w-4" aria-hidden="true" />
          )}
          {isBusy ? "Working..." : "Upload PDF"}
        </button>
      </div>
    </aside>
  );
}