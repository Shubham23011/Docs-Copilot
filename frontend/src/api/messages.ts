import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  buildApiHeaders,
} from "./client";
import type {
  Message,
  MessageCreateRequest,
  MessageSource,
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

export interface StreamMessageHandlers {
  onUserMessage?: (message: Message) => void;
  onSources?: (sources: MessageSource[]) => void;
  onToken?: (token: string) => void;
  onDone?: (assistantMessage: Message, sources: MessageSource[]) => void;
}

function parseSseBlock(block: string): { event: string; data: string } | null {
  const lines = block.split("\n");
  let event = "message";
  const dataLines: string[] = [];

  for (const line of lines) {
    if (!line || line.startsWith(":")) {
      continue;
    }
    if (line.startsWith("event:")) {
      event = line.slice("event:".length).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice("data:".length).trimStart());
    }
  }

  if (dataLines.length === 0) {
    return null;
  }

  return { event, data: dataLines.join("\n") };
}

export async function sendMessageStream(
  conversationId: string,
  request: MessageCreateRequest,
  handlers: StreamMessageHandlers,
): Promise<void> {
  const body = JSON.stringify(request);
  const response = await fetch(
    `${API_BASE_URL}/conversations/${conversationId}/messages/stream`,
    {
      method: "POST",
      headers: buildApiHeaders(undefined, { auth: true, body }),
      body,
    },
  );

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errorData = await response.json();
      message = errorData.detail ?? message;
    } catch {
      // Keep default error message.
    }
    throw new ApiError(message, response.status);
  }

  if (!response.body) {
    throw new ApiError("Streaming response body is unavailable.", 500);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let receivedDone = false;

  const processBlock = (rawBlock: string) => {
    const parsed = parseSseBlock(rawBlock);
    if (!parsed) {
      return;
    }

    const payload = JSON.parse(parsed.data);

    switch (parsed.event) {
      case "user_message":
        handlers.onUserMessage?.(payload.user_message as Message);
        break;
      case "sources":
        handlers.onSources?.((payload.sources ?? []) as MessageSource[]);
        break;
      case "token":
        if (typeof payload.token === "string") {
          handlers.onToken?.(payload.token);
        }
        break;
      case "done":
        receivedDone = true;
        handlers.onDone?.(
          payload.assistant_message as Message,
          (payload.sources ?? []) as MessageSource[],
        );
        break;
      case "error":
        throw new ApiError(
          payload.detail ?? "Unable to generate an answer at this time.",
          502,
        );
      default:
        break;
    }
  };

  while (true) {
    const { done, value } = await reader.read();

    if (done) {
      buffer += decoder.decode();
      break;
    }

    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

    let separatorIndex = buffer.indexOf("\n\n");
    while (separatorIndex !== -1) {
      const block = buffer.slice(0, separatorIndex);
      buffer = buffer.slice(separatorIndex + 2);
      processBlock(block);
      separatorIndex = buffer.indexOf("\n\n");
    }
  }

  const remaining = buffer.replace(/\r\n/g, "\n").trim();
  if (remaining) {
    processBlock(remaining);
  }

  if (!receivedDone) {
    throw new ApiError("Stream ended before completing the response.", 502);
  }
}
