export type MessageRole = "user" | "assistant";

export interface Message {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string;
  created_at: string;
}

export interface MessageSource {
  document_id: string;
  document_name: string;
  chunk_id: string;
  chunk_index: number;
  similarity_score: number | null;
  rerank_score?: number | null;
}

export interface ChatResponse {
  conversation_id: string;
  user_message: Message;
  assistant_message: Message;
  sources: MessageSource[];
}

export interface MessageCreateRequest {
  content: string;
}
