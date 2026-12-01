import { apiRequest } from "./client";
import type {
  Conversation,
  ConversationCreateRequest,
  ConversationListResponse,
} from "../types/conversation";

export async function getConversations(): Promise<ConversationListResponse> {
  return apiRequest<ConversationListResponse>("/conversations");
}

export async function createConversation(
  request: ConversationCreateRequest = {},
): Promise<Conversation> {
  return apiRequest<Conversation>("/conversations", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function deleteConversation(
  conversationId: string,
): Promise<void> {
  return apiRequest<void>(`/conversations/${conversationId}`, {
    method: "DELETE",
  });
}
