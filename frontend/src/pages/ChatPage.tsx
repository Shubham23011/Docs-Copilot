import ReactMarkdown from "react-markdown";
import { useTheme } from "../context/ThemeContext";
import remarkGfm from "remark-gfm";
import { useEffect, useState, type FormEvent } from "react";

import {
    getConversations,
    createConversation,
    deleteConversation,
} from "../api/conversations";

import { getMessages, sendMessage } from "../api/messages";

import type { Conversation } from "../types/conversation";
import type { Message, MessageSource } from "../types/message";

import { useAuth } from "../context/AuthContext";
import DocumentsPage from "./DocumentsPage";

import "./ChatPage.css";

export default function ChatPage() {
    const { user, logout } = useAuth();
    const { theme, toggleTheme } = useTheme();

    const [activeView, setActiveView] = useState<"chat" | "documents">("chat");

    const [conversations, setConversations] = useState<Conversation[]>([]);
    const [activeConversation, setActiveConversation] = useState<string | null>(null);
    const [messages, setMessages] = useState<Message[]>([]);
    const [sources, setSources] = useState<MessageSource[]>([]);
    const [input, setInput] = useState("");
    const [loading, setLoading] = useState(false);
    const [sending, setSending] = useState(false);
    const [error, setError] = useState("");

    useEffect(() => {
        async function loadConversations() {
            try {
                const response = await getConversations();
                setConversations(response.conversations);
            } catch {
                setError("Unable to load conversations.");
            } finally {
                setLoading(false);
            }
        }

        setLoading(true);
        loadConversations();
    }, []);

    useEffect(() => {
        if (!activeConversation) {
            setMessages([]);
            setSources([]);
            return;
        }

        let cancelled = false;

        async function loadMessages() {
            setMessages([]);
            setSources([]);
            setError("");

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

    async function handleNewConversation() {
        setError("");
        setActiveView("chat");

        try {
            const conversation = await createConversation();
            setConversations((previous) => [conversation, ...previous]);
            setActiveConversation(conversation.id);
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
                setActiveConversation(remaining[0]?.id ?? null);
            }
        } catch {
            setError("Unable to delete conversation.");
        }
    }

    async function handleSendMessage(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();

        const content = input.trim();

        if (!content || !activeConversation || sending) {
            return;
        }

        setInput("");
        setError("");
        setSending(true);

        try {
            const response = await sendMessage(activeConversation, { content });

            setMessages((previous) => [
                ...previous,
                response.user_message,
                response.assistant_message,
            ]);

            setSources(response.sources);
        } catch {
            setInput(content);
            setError("Unable to generate an answer. Please try again.");
        } finally {
            setSending(false);
        }
    }

    return (
        <div className="chat-workspace">
            <aside className="chat-sidebar">
                <div className="sidebar-brand">
                    <div className="brand-icon">D</div>
                    <span>Docs Copilot</span>
                </div>

                <button className="new-chat-button" onClick={handleNewConversation}>
                    + New conversation
                </button>

                <button
                    className="new-chat-button"
                    onClick={() => setActiveView("documents")}
                >
                    Documents
                </button>

                <button
                    className="theme-toggle-button"
                    onClick={toggleTheme}
                    aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
                    title={theme === "light" ? "Dark mode" : "Light mode"}
                >
                    <span className="theme-toggle-icon">
                        {theme === "light" ? "â˜¾" : "â˜€"}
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
                                onClick={() => {
                                    setActiveView("chat");
                                    setActiveConversation(conversation.id);
                                }}
                            >
                                {conversation.title || "New conversation"}
                            </button>

                            <button
                                className="delete-conversation"
                                title="Delete conversation"
                                onClick={() => handleDeleteConversation(conversation.id)}
                            >
                                Ã—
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
                        <span>Workspace member</span>
                    </div>

                    <button className="logout-button" onClick={logout}>
                        Logout
                    </button>
                </div>
            </aside>

            {activeView === "documents" ? (
                <DocumentsPage />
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
                                <div className="empty-chat-icon">âœ¦</div>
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
                                <div className="empty-chat-icon">âœ¦</div>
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
                                </div>
                                <div className="message-content">
                                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                        {message.content
                                            .replace(/\\([*_`~])/g, "$1")
                                            .replace(/\s+(?=\d+\.\s)/g, "\n")}
                                    </ReactMarkdown>
                                </div>
                            </article>
                        ))}

                        {sending && (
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
                                            Chunk {source.chunk_index + 1} Â· Semantic Similarity:{" "}
                                            {(source.similarity_score * 100).toFixed(1)}%
                                            {source.rerank_score !== undefined && (
                                                <>
                                                    {" "}Â· Cross-Encoder Score:{" "}
                                                    {source.rerank_score.toFixed(3)}
                                                </>
                                            )}
                                        </span>
                                    </div>
                                ))}
                            </div>
                        )}

                        {error && <div className="chat-error">{error}</div>}
                    </section>

                    <form className="chat-input-area" onSubmit={handleSendMessage}>
                        <textarea
                            value={input}
                            onChange={(event) => setInput(event.target.value)}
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
