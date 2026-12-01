
import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";

import {
  getDocuments,
  ingestDocument,
  ingestDocumentsBulk,
  ingestFiles,
  ingestTextDocument,
  deleteDocument,
} from "../api/documents";

import { ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

import type {
  Document,
  BulkDocumentIngestResponse,
  FileIngestResponse,
} from "../types/document";

import "./DocumentsPage.css";

const MAX_UPLOAD_FILES = 10;
const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
const ALLOWED_FILE_EXTENSIONS = [
  ".pdf",
  ".txt",
  ".md",
  ".docx",
  ".csv",
  ".xlsx",
  ".pptx",
];
const ACCEPTED_FILE_TYPES = [
  ".pdf",
  ".txt",
  ".md",
  ".docx",
  ".csv",
  ".xlsx",
  ".pptx",
  "application/pdf",
  "text/plain",
  "text/markdown",
  "text/csv",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
].join(",");

function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function isAllowedUploadFile(file: File): boolean {
  const lowerName = file.name.toLowerCase();
  return ALLOWED_FILE_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
}

export default function DocumentsPage() {
  const { user } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [documents, setDocuments] = useState<Document[]>([]);
  const [url, setUrl] = useState("");
  const [pasteTitle, setPasteTitle] = useState("");
  const [pasteContent, setPasteContent] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [isDraggingFiles, setIsDraggingFiles] = useState(false);
  const [bulkUrls, setBulkUrls] = useState("");
  const [loading, setLoading] = useState(true);
  const [ingesting, setIngesting] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [bulkResult, setBulkResult] =
    useState<BulkDocumentIngestResponse | null>(null);
  const [fileResult, setFileResult] =
    useState<FileIngestResponse | null>(null);

  async function loadDocuments() {
    try {
      const response = await getDocuments();
      setDocuments(response.documents);
    } catch {
      setError("Unable to load documents.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function fetchInitialDocuments() {
      try {
        const response = await getDocuments();
        if (!cancelled) {
          setDocuments(response.documents);
        }
      } catch {
        if (!cancelled) {
          setError("Unable to load documents.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    fetchInitialDocuments();

    return () => {
      cancelled = true;
    };
  }, []);

  function addSelectedFiles(incomingFiles: File[]) {
    if (incomingFiles.length === 0) {
      return;
    }

    setError("");
    setSuccess("");

    const validFiles: File[] = [];
    const rejectedMessages: string[] = [];

    for (const file of incomingFiles) {
      if (!isAllowedUploadFile(file)) {
        rejectedMessages.push(
          `"${file.name}" is not supported (allowed: ${ALLOWED_FILE_EXTENSIONS.join(", ")}).`,
        );
        continue;
      }

      if (file.size === 0) {
        rejectedMessages.push(`"${file.name}" is empty.`);
        continue;
      }

      if (file.size > MAX_UPLOAD_BYTES) {
        rejectedMessages.push(
          `"${file.name}" exceeds the 50 MB file size limit.`,
        );
        continue;
      }

      validFiles.push(file);
    }

    setSelectedFiles((previous) => {
      const combined = [...previous];

      for (const file of validFiles) {
        const alreadyAdded = combined.some(
          (existing) =>
            existing.name === file.name &&
            existing.size === file.size &&
            existing.lastModified === file.lastModified,
        );

        if (!alreadyAdded) {
          combined.push(file);
        }
      }

      if (combined.length > MAX_UPLOAD_FILES) {
        rejectedMessages.push(
          `You can upload a maximum of ${MAX_UPLOAD_FILES} files at once.`,
        );
        return combined.slice(0, MAX_UPLOAD_FILES);
      }

      return combined;
    });

    if (rejectedMessages.length > 0) {
      setError(rejectedMessages[0]);
    }
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    addSelectedFiles(files);
    event.target.value = "";
  }

  function handleFileDragOver(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    if (!ingesting) {
      setIsDraggingFiles(true);
    }
  }

  function handleFileDragLeave(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setIsDraggingFiles(false);
  }

  function handleFileDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setIsDraggingFiles(false);

    if (ingesting) {
      return;
    }

    const files = Array.from(event.dataTransfer.files ?? []);
    addSelectedFiles(files);
  }

  function handleRemoveFile(indexToRemove: number) {
    setSelectedFiles((previous) =>
      previous.filter((_, index) => index !== indexToRemove),
    );
  }

  function handleClearFiles() {
    setSelectedFiles([]);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  async function handleFileUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!user || selectedFiles.length === 0 || ingesting) {
      return;
    }

    if (selectedFiles.length > MAX_UPLOAD_FILES) {
      setError(`You can upload a maximum of ${MAX_UPLOAD_FILES} files at once.`);
      return;
    }

    setError("");
    setSuccess("");
    setBulkResult(null);
    setFileResult(null);
    setIngesting(true);

    try {
      const result = await ingestFiles(selectedFiles);

      setFileResult(result);
      setSelectedFiles([]);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }

      if (result.successful > 0) {
        setSuccess(
          `File upload completed: ${result.successful} successful, ${result.failed} failed.`,
        );
      } else if (result.failed > 0) {
        setError(
          `File upload completed with ${result.failed} failed ${
            result.failed === 1 ? "file" : "files"
          }.`,
        );
      }

      await loadDocuments();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to upload these files.",
      );
    } finally {
      setIngesting(false);
    }
  }

  async function handleIngest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!user || !url.trim() || ingesting) {
      return;
    }

    setError("");
    setSuccess("");
    setBulkResult(null);
    setFileResult(null);
    setIngesting(true);

    try {
      const document = await ingestDocument({
        organization_id: user.organization_id,
        source_url: url.trim(),
      });

      setUrl("");
      setSuccess(`Successfully ingested "${document.name}".`);

      await loadDocuments();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to ingest this document.",
      );
    } finally {
      setIngesting(false);
    }
  }

  async function handleTextIngest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!user || !pasteTitle.trim() || !pasteContent.trim() || ingesting) {
      return;
    }

    setError("");
    setSuccess("");
    setBulkResult(null);
    setFileResult(null);
    setIngesting(true);

    try {
      const document = await ingestTextDocument({
        title: pasteTitle.trim(),
        content: pasteContent.trim(),
      });

      setPasteTitle("");
      setPasteContent("");
      setSuccess(`Successfully ingested "${document.name}".`);

      await loadDocuments();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to ingest pasted text.",
      );
    } finally {
      setIngesting(false);
    }
  }

  async function handleBulkIngest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!user || ingesting) {
      return;
    }

    const sourceUrls = bulkUrls
      .split(/\r?\n/)
      .map((item) => item.trim())
      .filter(Boolean);

    if (sourceUrls.length === 0) {
      setError("Enter at least one URL.");
      return;
    }

    if (sourceUrls.length > 20) {
      setError("You can ingest a maximum of 20 URLs at once.");
      return;
    }

    setError("");
    setSuccess("");
    setBulkResult(null);
    setFileResult(null);
    setIngesting(true);

    try {
      const result = await ingestDocumentsBulk({
        organization_id: user.organization_id,
        source_urls: sourceUrls,
      });

      setBulkResult(result);
      setBulkUrls("");

      setSuccess(
        `Bulk ingestion completed: ${result.successful} successful, ${result.failed} failed.`,
      );

      await loadDocuments();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to process bulk ingestion.",
      );
    } finally {
      setIngesting(false);
    }
  }

  async function handleDelete(document: Document) {
    const confirmed = window.confirm(
      `Delete "${document.name}"? This action cannot be undone.`,
    );

    if (!confirmed) {
      return;
    }

    setError("");
    setSuccess("");
    setDeletingId(document.id);

    try {
      await deleteDocument(document.id);

      setDocuments((previous) =>
        previous.filter((item) => item.id !== document.id),
      );

      setSuccess(`"${document.name}" was deleted.`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to delete this document.",
      );
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <main className="documents-page">
      <header className="documents-header">
        <div>
          <h1>Documents</h1>
          <p>Manage the documentation available to your AI assistant.</p>
        </div>

        <div className="document-count">
          {documents.length} documents
        </div>
      </header>

      <section className="ingest-card">
        <h2>Add documentation</h2>
        <p>Enter a public webpage URL to ingest its content.</p>

        <form onSubmit={handleIngest} className="ingest-form">
          <input
            type="url"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            placeholder="https://example.com/documentation"
            required
          />

          <button type="submit" disabled={ingesting || !url.trim()}>
            {ingesting ? "Ingesting..." : "Ingest URL"}
          </button>
        </form>
      </section>

      <section className="ingest-card">
        <h2>Upload documents</h2>
        <p>
          Upload up to 10 PDF, TXT, Markdown (.md), Word (.docx), CSV, Excel
          (.xlsx), or PowerPoint (.pptx) files (max 50 MB per file, up to 500 PDF
          pages).
        </p>

        <form onSubmit={handleFileUpload} className="file-ingest-form">
          <label
            htmlFor="document-file-upload"
            className={`file-dropzone ${isDraggingFiles ? "dragging" : ""} ${
              ingesting ? "disabled" : ""
            }`}
            onDragOver={handleFileDragOver}
            onDragLeave={handleFileDragLeave}
            onDrop={handleFileDrop}
          >
            <input
              id="document-file-upload"
              ref={fileInputRef}
              type="file"
              accept={ACCEPTED_FILE_TYPES}
              multiple
              onChange={handleFileChange}
              disabled={ingesting}
              className="file-input-hidden"
            />
            <strong>
              Click to choose PDF, TXT, MD, DOCX, CSV, XLSX, or PPTX files
            </strong>
            <span>or drag and drop them here</span>
          </label>

          {selectedFiles.length > 0 && (
            <div className="selected-files-list">
              {selectedFiles.map((file, index) => (
                <div
                  key={`${file.name}-${file.size}-${file.lastModified}`}
                  className="selected-file-item"
                >
                  <div className="selected-file-meta">
                    <strong>{file.name}</strong>
                    <span>{formatFileSize(file.size)}</span>
                  </div>

                  <button
                    type="button"
                    className="selected-file-remove"
                    onClick={() => handleRemoveFile(index)}
                    disabled={ingesting}
                    aria-label={`Remove ${file.name}`}
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="file-ingest-actions">
            <button
              type="submit"
              disabled={ingesting || selectedFiles.length === 0}
            >
              {ingesting
                ? "Uploading files..."
                : selectedFiles.length === 0
                  ? "Upload files"
                  : `Upload ${selectedFiles.length} ${
                      selectedFiles.length === 1 ? "file" : "files"
                    }`}
            </button>

            {selectedFiles.length > 0 && (
              <button
                type="button"
                className="file-clear-button"
                onClick={handleClearFiles}
                disabled={ingesting}
              >
                Clear selection
              </button>
            )}
          </div>
        </form>
      </section>

      <section className="ingest-card">
        <h2>Paste text or notes</h2>
        <p>
          Directly ingest meeting notes, runbooks, Slack threads, or plain
          documentation text.
        </p>

        <form onSubmit={handleTextIngest} className="paste-ingest-form">
          <input
            type="text"
            value={pasteTitle}
            onChange={(event) => setPasteTitle(event.target.value)}
            placeholder="Document title (e.g., Q4 Architecture Notes)"
            maxLength={200}
            disabled={ingesting}
            required
          />

          <textarea
            value={pasteContent}
            onChange={(event) => setPasteContent(event.target.value)}
            placeholder="Paste documentation text, notes, or markdown here..."
            rows={6}
            disabled={ingesting}
            required
          />

          <button
            type="submit"
            disabled={ingesting || !pasteTitle.trim() || !pasteContent.trim()}
          >
            {ingesting ? "Ingesting text..." : "Ingest text"}
          </button>
        </form>
      </section>

      <section className="ingest-card">
        <h2>Bulk ingestion</h2>
        <p>Enter up to 20 URLs, one URL per line.</p>

        <form onSubmit={handleBulkIngest} className="bulk-ingest-form">
          <textarea
            value={bulkUrls}
            onChange={(event) => setBulkUrls(event.target.value)}
            placeholder={
              "https://example.com/docs\nhttps://fastapi.tiangolo.com/\nhttps://docs.pydantic.dev/"
            }
            rows={5}
            disabled={ingesting}
          />

          <button
            type="submit"
            disabled={ingesting || !bulkUrls.trim()}
          >
            {ingesting ? "Processing URLs..." : "Ingest all URLs"}
          </button>
        </form>
      </section>

      {error && <div className="documents-error">{error}</div>}
      {success && <div className="documents-success">{success}</div>}

      {fileResult && (
        <section className="bulk-result">
          <h3>File upload results</h3>

          <p>Total files: {fileResult.total_files}</p>
          <p>Successful: {fileResult.successful}</p>
          <p>Failed: {fileResult.failed}</p>

          {fileResult.failures.length > 0 && (
            <div className="bulk-failures">
              <h4>Failed files</h4>

              {fileResult.failures.map((failure, index) => (
                <div key={`${failure.filename}-${index}`}>
                  <strong>{failure.filename}</strong>
                  <span>{failure.error}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {bulkResult && (
        <section className="bulk-result">
          <h3>Bulk ingestion results</h3>

          <p>Total URLs: {bulkResult.total_urls}</p>
          <p>Successful: {bulkResult.successful}</p>
          <p>Failed: {bulkResult.failed}</p>

          {bulkResult.failures.length > 0 && (
            <div className="bulk-failures">
              <h4>Failed URLs</h4>

              {bulkResult.failures.map((failure) => (
                <div key={failure.source_url}>
                  <strong>{failure.source_url}</strong>
                  <span>{failure.error}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <section className="documents-list-section">
        <div className="documents-list-header">
          <h2>Ingested documents</h2>
          <span>{documents.length} total</span>
        </div>

        {loading ? (
          <p className="documents-muted">Loading documents...</p>
        ) : documents.length === 0 ? (
          <div className="documents-empty">
            <h3>No documents yet</h3>
            <p>Ingest a URL, upload a file, or paste text to get started.</p>
          </div>
        ) : (
          <div className="documents-list">
            {documents.map((document) => (
              <article className="document-item" key={document.id}>
                <div className="document-info">
                  <h3>{document.name}</h3>

                  {document.source_url ? (
                    document.source_url.startsWith("file://") ? (
                      <span className="document-source-file">
                        Uploaded file:{" "}
                        {document.source_url.slice("file://".length)}
                      </span>
                    ) : (
                      <a
                        href={document.source_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {document.source_url}
                      </a>
                    )
                  ) : (
                    <span className="document-source-file">Pasted text</span>
                  )}

                  <div className="document-metadata">
                    <span>{document.chunk_count} chunks</span>
                    <span>{document.status}</span>
                    <span>
                      {new Date(document.created_at).toLocaleDateString()}
                    </span>
                  </div>
                </div>

                <button
                  className="document-delete-button"
                  onClick={() => handleDelete(document)}
                  disabled={deletingId === document.id}
                >
                  {deletingId === document.id ? "Deleting..." : "Delete"}
                </button>
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
