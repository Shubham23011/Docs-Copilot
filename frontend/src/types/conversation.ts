export interface Conversation {
  id: string;
  organization_id: string;
  user_id: string;
  title: string | null;
  created_at: string;
}

export interface ConversationCreateRequest {
  title?: string | null;
}

export interface ConversationListResponse {
  total_conversations: number;
  conversations: Conversation[];
}
