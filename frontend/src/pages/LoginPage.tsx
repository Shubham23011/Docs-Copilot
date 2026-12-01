
import { useState, type FormEvent } from "react";
import { useTheme } from "../context/ThemeContext";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";
import "./LoginPage.css";

export default function LoginPage() {
    const { login } = useAuth();
    const { theme, toggleTheme } = useTheme();

    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [submitting, setSubmitting] = useState(false);

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setError("");
        setSubmitting(true);

        try {
            await login({
                email: email.trim(),
                password,
            });
        } catch (err) {
            setError(
                err instanceof ApiError
                    ? err.message
                    : "Unable to connect to the server. Please try again.",
            );
        } finally {
            setSubmitting(false);
        }
    }

    return (
        <main className="login-page">
            <button
                type="button"
                className="login-theme-toggle"
                onClick={toggleTheme}
                aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
            >
                {theme === "light" ? "â˜¾ Dark mode" : "â˜€ Light mode"}
            </button>

            <section className="login-card">
                <div className="login-brand">
                    <div className="brand-icon">D</div>
                    <h1>Docs Copilot</h1>
                    <p>Your documentation, intelligently connected.</p>
                </div>

                <div className="login-heading">
                    <h2>Welcome back</h2>
                    <p>Sign in to continue to your workspace.</p>
                </div>

                <form onSubmit={handleSubmit}>
                    <label htmlFor="email">Email address</label>
                    <input
                        id="email"
                        type="email"
                        placeholder="you@company.com"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        required
                    />

                    <label htmlFor="password">Password</label>
                    <input
                        id="password"
                        type="password"
                        placeholder="Enter your password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        required
                    />

                    {error && <div className="login-error">{error}</div>}

                    <button type="submit" disabled={submitting}>
                        {submitting ? "Signing in..." : "Sign in"}
                    </button>
                </form>

                <p className="login-footer">
                    Secure documentation access for your organization.
                </p>
            </section>
        </main>
    );
}
