
export interface Document {
  id: string;
  organization_id: string;
  name: string;
  source_url: string | null;
  status: string;
  chunk_count: number;
  created_at: string;
}

export interface DocumentListResponse {
  total_documents: number;
  documents: Document[];
}

export interface DocumentIngestRequest {
  organization_id: string;
  source_url: string;
}

export interface DocumentIngestResponse {
  id: string;
  organization_id: string;
  name: string;
  source_url: string | null;
  status: string;
  chunk_count: number;
}

export interface TextDocumentIngestRequest {
  title: string;
  content: string;
}

export interface DocumentIngestFailure {
  source_url: string;
  error: string;
}

export interface BulkDocumentIngestRequest {
  organization_id: string;
  source_urls: string[];
}

export interface BulkDocumentIngestResponse {
  total_urls: number;
  successful: number;
  failed: number;
  documents: DocumentIngestResponse[];
  failures: DocumentIngestFailure[];
}

export interface FileIngestFailure {
  filename: string;
  error: string;
}

export interface FileIngestResponse {
  total_files: number;
  successful: number;
  failed: number;
  documents: DocumentIngestResponse[];
  failures: FileIngestFailure[];
}
