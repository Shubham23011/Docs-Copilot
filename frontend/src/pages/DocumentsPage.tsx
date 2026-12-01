
import { useEffect, useState, type FormEvent } from "react";

import {
  getDocuments,
  ingestDocument,
  ingestDocumentsBulk,
  deleteDocument,
} from "../api/documents";

import { ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

import type {
  Document,
  BulkDocumentIngestResponse,
} from "../types/document";

import "./DocumentsPage.css";

export default function DocumentsPage() {
  const { user } = useAuth();

  const [documents, setDocuments] = useState<Document[]>([]);
  const [url, setUrl] = useState("");
  const [bulkUrls, setBulkUrls] = useState("");
  const [loading, setLoading] = useState(true);
  const [ingesting, setIngesting] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [bulkResult, setBulkResult] =
    useState<BulkDocumentIngestResponse | null>(null);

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
    loadDocuments();
  }, []);

  async function handleIngest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!user || !url.trim() || ingesting) {
      return;
    }

    setError("");
    setSuccess("");
    setBulkResult(null);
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
            <p>Ingest a documentation URL to get started.</p>
          </div>
        ) : (
          <div className="documents-list">
            {documents.map((document) => (
              <article className="document-item" key={document.id}>
                <div className="document-info">
                  <h3>{document.name}</h3>

                  {document.source_url && (
                    <a
                      href={document.source_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {document.source_url}
                    </a>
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
