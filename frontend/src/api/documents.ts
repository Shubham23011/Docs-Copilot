
import { apiRequest } from "./client";

import type {
  DocumentListResponse,
  DocumentIngestRequest,
  DocumentIngestResponse,
  BulkDocumentIngestRequest,
  BulkDocumentIngestResponse,
  FileIngestResponse,
  TextDocumentIngestRequest,
} from "../types/document";

export async function getDocuments(): Promise<DocumentListResponse> {
  return apiRequest<DocumentListResponse>("/documents");
}

export async function ingestDocument(
  request: DocumentIngestRequest,
): Promise<DocumentIngestResponse> {
  return apiRequest<DocumentIngestResponse>("/documents/ingest", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function ingestDocumentsBulk(
  request: BulkDocumentIngestRequest,
): Promise<BulkDocumentIngestResponse> {
  return apiRequest<BulkDocumentIngestResponse>("/documents/ingest/bulk", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function ingestFiles(
  files: File[],
): Promise<FileIngestResponse> {
  const formData = new FormData();

  for (const file of files) {
    formData.append("files", file);
  }

  return apiRequest<FileIngestResponse>("/documents/ingest/files", {
    method: "POST",
    body: formData,
  });
}

export async function ingestTextDocument(
  request: TextDocumentIngestRequest,
): Promise<DocumentIngestResponse> {
  return apiRequest<DocumentIngestResponse>("/documents/ingest/text", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function deleteDocument(
  documentId: string,
): Promise<void> {
  return apiRequest<void>(`/documents/${documentId}`, {
    method: "DELETE",
  });
}
