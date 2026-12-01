import { apiRequest } from "./client";
import type {
  Message,
  MessageCreateRequest,
  ChatResponse,
} from "../types/message";

export async function getMessages(
  conversationId: string,
): Promise<Message[]> {
  return apiRequest<Message[]>(
    `/conversations/${conversationId}/messages`,
  );
}

export async function sendMessage(
  conversationId: string,
  request: MessageCreateRequest,
): Promise<ChatResponse> {
  return apiRequest<ChatResponse>(
    `/conversations/${conversationId}/messages`,
    {
      method: "POST",
      body: JSON.stringify(request),
    },
  );
}
