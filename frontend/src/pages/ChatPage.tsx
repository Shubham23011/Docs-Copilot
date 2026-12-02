import ReactMarkdown from "react-markdown";
import { useTheme } from "../context/ThemeContext";
import remarkGfm from "remark-gfm";
import {
    useEffect,
    useRef,
    useState,
    type FormEvent,
    type KeyboardEvent,
} from "react";

import {
    getConversations,
    createConversation,
    deleteConversation,
} from "../api/conversations";

import { getMessages, sendMessageStream } from "../api/messages";

import type { Conversation } from "../types/conversation";
import type { Message, MessageSource } from "../types/message";

import { useAuth } from "../context/AuthContext";
import DocumentsPage from "./DocumentsPage";
import InvitationsPage from "./InvitationsPage";

import "./ChatPage.css";

function formatAssistantMarkdown(content: string): string {
    const parts = content.split(/(```[\s\S]*?```)/g);

    return parts
        .map((part, index) => {
            if (index % 2 === 1) {
                return part;
            }

            return part
                .replace(/\\([*_`~])/g, "$1")
                .replace(/<br\s*\/?>/gi, "; ")
                .replace(/<\/li>\s*<li[^>]*>/gi, "; ")
                .replace(/<\/?(?:ul|ol|li)[^>]*>/gi, " ")
                .replace(/[ \t]{2,}/g, " ")
                .replace(/ ;/g, ";");
        })
        .join("");
}

export default function ChatPage() {
    const { user, logout } = useAuth();
    const { theme, toggleTheme } = useTheme();

    const [activeView, setActiveView] = useState<
        "chat" | "documents" | "invitations"
    >("chat");
    const [sidebarOpen, setSidebarOpen] = useState(false);

    const [conversations, setConversations] = useState<Conversation[]>([]);
    const [activeConversation, setActiveConversation] = useState<string | null>(null);
    const [messages, setMessages] = useState<Message[]>([]);
    const [sources, setSources] = useState<MessageSource[]>([]);
    const [input, setInput] = useState("");
    const [loading, setLoading] = useState(true);
    const [sending, setSending] = useState(false);
    const [waitingForFirstToken, setWaitingForFirstToken] = useState(false);
    const [streamingMessageId, setStreamingMessageId] = useState<string | null>(
        null,
    );
    const [error, setError] = useState("");
    const messagesEndRef = useRef<HTMLDivElement | null>(null);

    function selectConversation(conversationId: string | null) {
        setActiveView("chat");
        setActiveConversation(conversationId);
        setMessages([]);
        setSources([]);
        setError("");
        setSidebarOpen(false);
    }

    useEffect(() => {
        let cancelled = false;

        async function loadConversations() {
            try {
                const response = await getConversations();
                if (!cancelled) {
                    setConversations(response.conversations);
                }
            } catch {
                if (!cancelled) {
                    setError("Unable to load conversations.");
                }
            } finally {
                if (!cancelled) {
                    setLoading(false);
                }
            }
        }

        loadConversations();

        return () => {
            cancelled = true;
        };
    }, []);

    useEffect(() => {
        if (!activeConversation) {
            return;
        }

        let cancelled = false;

        async function loadMessages() {
            try {
                const response = await getMessages(activeConversation!);

                if (!cancelled) {
                    setMessages(response);
                }
            } catch {
                if (!cancelled) {
                    setError("Unable to load messages.");
                }
            }
        }

        loadMessages();

        return () => {
            cancelled = true;
        };
    }, [activeConversation]);

    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [messages, waitingForFirstToken]);

    async function handleNewConversation() {
        setError("");
        setActiveView("chat");
        setSidebarOpen(false);

        try {
            const conversation = await createConversation();
            setConversations((previous) => [conversation, ...previous]);
            selectConversation(conversation.id);
        } catch {
            setError("Unable to create a new conversation.");
        }
    }

    async function handleDeleteConversation(id: string) {
        try {
            await deleteConversation(id);

            const remaining = conversations.filter((item) => item.id !== id);
            setConversations(remaining);

            if (activeConversation === id) {
                selectConversation(remaining[0]?.id ?? null);
            }
        } catch {
            setError("Unable to delete conversation.");
        }
    }

    async function submitMessage() {
        const content = input.trim();

        if (!content || !activeConversation || sending) {
            return;
        }

        const tempUserId = `temp-user-${Date.now()}`;
        const tempAssistantId = `temp-assistant-${Date.now()}`;
        const nowIso = new Date().toISOString();

        const optimisticUserMessage: Message = {
            id: tempUserId,
            conversation_id: activeConversation,
            role: "user",
            content,
            created_at: nowIso,
        };

        setInput("");
        setError("");
        setSources([]);
        setSending(true);
        setWaitingForFirstToken(true);
        setStreamingMessageId(tempAssistantId);
        setMessages((previous) => [...previous, optimisticUserMessage]);

        let currentUserId = tempUserId;
        let hasAssistantContent = false;

        try {
            await sendMessageStream(
                activeConversation,
                { content },
                {
                    onUserMessage: (savedUserMessage) => {
                        currentUserId = savedUserMessage.id;
                        setMessages((previous) =>
                            previous.map((item) =>
                                item.id === tempUserId ? savedUserMessage : item,
                            ),
                        );
                    },
                    onSources: (incomingSources) => {
                        setSources(incomingSources);
                    },
                    onToken: (token) => {
                        if (!hasAssistantContent) {
                            hasAssistantContent = true;
                            setWaitingForFirstToken(false);
                            setMessages((previous) => [
                                ...previous,
                                {
                                    id: tempAssistantId,
                                    conversation_id: activeConversation,
                                    role: "assistant",
                                    content: token,
                                    created_at: new Date().toISOString(),
                                },
                            ]);
                            return;
                        }

                        setMessages((previous) =>
                            previous.map((item) =>
                                item.id === tempAssistantId
                                    ? { ...item, content: item.content + token }
                                    : item,
                            ),
                        );
                    },
                    onDone: (assistantMessage, finalSources) => {
                        setWaitingForFirstToken(false);
                        setStreamingMessageId(null);
                        setSources(finalSources);
                        setMessages((previous) => {
                            const hasPlaceholder = previous.some(
                                (item) => item.id === tempAssistantId,
                            );
                            if (hasPlaceholder) {
                                return previous.map((item) =>
                                    item.id === tempAssistantId
                                        ? assistantMessage
                                        : item,
                                );
                            }
                            return [...previous, assistantMessage];
                        });
                    },
                },
            );
        } catch {
            if (!hasAssistantContent && currentUserId === tempUserId) {
                setInput(content);
                setMessages((previous) =>
                    previous.filter(
                        (item) =>
                            item.id !== tempUserId &&
                            item.id !== tempAssistantId,
                    ),
                );
            }
            setError("Unable to generate an answer. Please try again.");
        } finally {
            setWaitingForFirstToken(false);
            setStreamingMessageId(null);
            setSending(false);
        }
    }

    async function handleSendMessage(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        await submitMessage();
    }

    async function handleInputKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            await submitMessage();
        }
    }

    return (
        <div className="chat-workspace">
            <header className="mobile-topbar">
                <button
                    type="button"
                    className="mobile-menu-button"
                    onClick={() => setSidebarOpen(true)}
                    aria-label="Open navigation menu"
                >
                    ☰
                </button>

                <div className="mobile-topbar-brand">
                    <div className="brand-icon">D</div>
                    <span>Docs Copilot</span>
                </div>

                <button
                    type="button"
                    className="mobile-new-chat-button"
                    onClick={handleNewConversation}
                >
                    + New
                </button>
            </header>

            {sidebarOpen && (
                <div
                    className="sidebar-backdrop"
                    onClick={() => setSidebarOpen(false)}
                    aria-hidden="true"
                />
            )}

            <aside className={`chat-sidebar ${sidebarOpen ? "open" : ""}`}>
                <div className="sidebar-brand">
                    <div className="sidebar-brand-group">
                        <div className="brand-icon">D</div>
                        <span>Docs Copilot</span>
                    </div>

                    <button
                        type="button"
                        className="sidebar-close-button"
                        onClick={() => setSidebarOpen(false)}
                        aria-label="Close navigation menu"
                    >
                        ×
                    </button>
                </div>

                <button className="new-chat-button" onClick={handleNewConversation}>
                    + New conversation
                </button>

                <button
                    className="new-chat-button"
                    onClick={() => {
                        setActiveView("documents");
                        setSidebarOpen(false);
                    }}
                >
                    Documents
                </button>

                {user?.role === "admin" && (
                    <button
                        className="new-chat-button"
                        onClick={() => {
                            setActiveView("invitations");
                            setSidebarOpen(false);
                        }}
                    >
                        Team Invites
                    </button>
                )}

                <button
                    className="theme-toggle-button"
                    onClick={toggleTheme}
                    aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
                    title={theme === "light" ? "Dark mode" : "Light mode"}
                >
                    <span className="theme-toggle-icon">
                        {theme === "light" ? "" : ""}
                    </span>
                    <span className="theme-toggle-label">
                        {theme === "light" ? "Dark mode" : "Light mode"}
                    </span>
                </button>

                <div className="conversation-section">
                    <p className="sidebar-label">YOUR CONVERSATIONS</p>

                    {loading && <p className="sidebar-muted">Loading...</p>}

                    {!loading && conversations.length === 0 && (
                        <p className="sidebar-muted">No conversations yet.</p>
                    )}

                    {conversations.map((conversation) => (
                        <div
                            key={conversation.id}
                            className={`conversation-item ${activeConversation === conversation.id && activeView === "chat"
                                ? "active"
                                : ""
                                }`}
                        >
                            <button
                                className="conversation-select"
                                onClick={() => selectConversation(conversation.id)}
                            >
                                {conversation.title || "New conversation"}
                            </button>

                            <button
                                className="delete-conversation"
                                title="Delete conversation"
                                onClick={() => handleDeleteConversation(conversation.id)}
                            >
                                ×
                            </button>
                        </div>
                    ))}
                </div>

                <div className="sidebar-user">
                    <div className="user-avatar">
                        {user?.email.charAt(0).toUpperCase()}
                    </div>

                    <div className="user-details">
                        <strong>{user?.email}</strong>
                        <span>
                            {user?.role === "admin"
                                ? "Workspace admin"
                                : "Workspace member"}
                        </span>
                    </div>

                    <button className="logout-button" onClick={logout}>
                        Logout
                    </button>
                </div>
            </aside>

            {activeView === "documents" ? (
                <DocumentsPage />
            ) : activeView === "invitations" && user?.role === "admin" ? (
                <InvitationsPage />
            ) : (
                <main className="chat-main">
                    <header className="chat-header">
                        <div>
                            <h1>Documentation Assistant</h1>
                            <p>Ask questions about your organization's documents.</p>
                        </div>
                    </header>

                    <section className="chat-messages">
                        {!activeConversation && (
                            <div className="empty-chat">
                                <div className="empty-chat-icon">✦</div>
                                <h2>Your knowledge, one question away.</h2>
                                <p>
                                    Create a conversation to start asking questions about your
                                    documents.
                                </p>
                                <button onClick={handleNewConversation}>
                                    Start a conversation
                                </button>
                            </div>
                        )}

                        {activeConversation && messages.length === 0 && !sending && (
                            <div className="empty-chat">
                                <div className="empty-chat-icon">✦</div>
                                <h2>What would you like to know?</h2>
                                <p>Ask a question about your ingested documentation.</p>
                            </div>
                        )}

                        {messages.map((message) => (
                            <article
                                key={message.id}
                                className={`message ${message.role}`}
                            >
                                <div className="message-role">
                                    {message.role === "user" ? "You" : "Docs Copilot"}
                                    {message.id === streamingMessageId && (
                                        <span className="streaming-indicator">
                                            Streaming...
                                        </span>
                                    )}
                                </div>
                                <div className="message-content">
                                    {message.role === "user" ? (
                                        message.content
                                    ) : (
                                        <ReactMarkdown
                                            remarkPlugins={[remarkGfm]}
                                            components={{
                                                table: ({ children }) => (
                                                    <div className="table-scroll">
                                                        <table>{children}</table>
                                                    </div>
                                                ),
                                            }}
                                        >
                                            {formatAssistantMarkdown(message.content)}
                                        </ReactMarkdown>
                                    )}
                                </div>
                            </article>
                        ))}

                        {waitingForFirstToken && (
                            <div className="assistant-thinking">
                                Docs Copilot is searching your documentation...
                            </div>
                        )}

                        {sources.length > 0 && (
                            <div className="message-sources">
                                <h3>Sources</h3>

                                {sources.map((source) => (
                                    <div key={source.chunk_id} className="source-item">
                                        <strong>{source.document_name}</strong>
                                        <span>
                                            Chunk {source.chunk_index + 1}
                                            {source.similarity_score !== null &&
                                                source.similarity_score !== undefined && (
                                                    <>
                                                        {" "}· Semantic Similarity:{" "}
                                                        {(source.similarity_score * 100).toFixed(1)}%
                                                    </>
                                                )}
                                            {source.rerank_score !== null &&
                                                source.rerank_score !== undefined && (
                                                    <>
                                                        {" "}· Cross-Encoder Score:{" "}
                                                        {source.rerank_score.toFixed(3)}
                                                    </>
                                                )}
                                        </span>
                                    </div>
                                ))}
                            </div>
                        )}

                        {error && <div className="chat-error">{error}</div>}
                        <div ref={messagesEndRef} />
                    </section>

                    <form className="chat-input-area" onSubmit={handleSendMessage}>
                        <textarea
                            value={input}
                            onChange={(event) => setInput(event.target.value)}
                            onKeyDown={handleInputKeyDown}
                            placeholder={
                                activeConversation
                                    ? "Ask a question about your documents..."
                                    : "Start a new conversation first..."
                            }
                            disabled={!activeConversation || sending}
                            rows={2}
                        />

                        <button
                            type="submit"
                            disabled={!activeConversation || !input.trim() || sending}
                        >
                            {sending ? "Thinking..." : "Send"}
                        </button>
                    </form>
                </main>
            )}
        </div>
    );
}
