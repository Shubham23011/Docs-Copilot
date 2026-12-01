
import { useState, type FormEvent } from "react";
import { useTheme } from "../context/ThemeContext";
import { useAuth } from "../context/AuthContext";
import { registerUser } from "../api/auth";
import { ApiError } from "../api/client";
import "./LoginPage.css";

function getInitialInviteToken(): string {
    const params = new URLSearchParams(window.location.search);
    return params.get("invite")?.trim() ?? "";
}

export default function LoginPage() {
    const { login } = useAuth();
    const { theme, toggleTheme } = useTheme();

    const initialInvite = getInitialInviteToken();
    const [mode, setMode] = useState<"login" | "register">(
        initialInvite ? "register" : "login",
    );
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [invitationToken, setInvitationToken] = useState(initialInvite);
    const [confirmPassword, setConfirmPassword] = useState("");
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");
    const [submitting, setSubmitting] = useState(false);

    function switchMode(nextMode: "login" | "register") {
        setMode(nextMode);
        setError("");
        setSuccess("");
        setPassword("");
        setConfirmPassword("");
    }

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setError("");
        setSuccess("");

        if (mode === "register") {
            const trimmedToken = invitationToken.trim();
            if (trimmedToken.length < 32) {
                setError("Please enter a valid invitation token.");
                return;
            }
            if (password.length < 8) {
                setError("Password must be at least 8 characters.");
                return;
            }
            if (password !== confirmPassword) {
                setError("Passwords do not match.");
                return;
            }

            setSubmitting(true);
            try {
                const createdUser = await registerUser({
                    invitation_token: trimmedToken,
                    password,
                });

                if (window.location.search) {
                    window.history.replaceState(
                        {},
                        "",
                        window.location.pathname,
                    );
                }

                setMode("login");
                setEmail(createdUser.email);
                setInvitationToken("");
                setPassword("");
                setConfirmPassword("");
                setSuccess(
                    `Account created for ${createdUser.email}. You can now sign in.`,
                );
            } catch (err) {
                setError(
                    err instanceof ApiError
                        ? err.message
                        : "Unable to complete registration. Please try again.",
                );
            } finally {
                setSubmitting(false);
            }
            return;
        }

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
                {theme === "light" ? " Dark mode" : " Light mode"}
            </button>

            <section className="login-card">
                <div className="login-brand">
                    <div className="brand-icon">D</div>
                    <h1>Docs Copilot</h1>
                    <p>Your documentation, intelligently connected.</p>
                </div>

                <div className="login-heading">
                    <h2>{mode === "login" ? "Welcome back" : "Accept your invitation"}</h2>
                    <p>
                        {mode === "login"
                            ? "Sign in to continue to your workspace."
                            : "Create your account using an organization invitation token."}
                    </p>
                </div>

                <form onSubmit={handleSubmit}>
                    {mode === "login" ? (
                        <>
                            <label htmlFor="email">Email address</label>
                            <input
                                id="email"
                                type="email"
                                placeholder="you@company.com"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                required
                            />
                        </>
                    ) : (
                        <>
                            <label htmlFor="invitation-token">Invitation token</label>
                            <input
                                id="invitation-token"
                                type="text"
                                placeholder="Paste your invitation token"
                                value={invitationToken}
                                onChange={(e) => setInvitationToken(e.target.value)}
                                minLength={32}
                                maxLength={128}
                                required
                            />
                        </>
                    )}

                    <label htmlFor="password">Password</label>
                    <input
                        id="password"
                        type="password"
                        placeholder={
                            mode === "login"
                                ? "Enter your password"
                                : "Create a password (min 8 characters)"
                        }
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        minLength={mode === "register" ? 8 : undefined}
                        maxLength={mode === "register" ? 128 : undefined}
                        required
                    />

                    {mode === "register" && (
                        <>
                            <label htmlFor="confirm-password">Confirm password</label>
                            <input
                                id="confirm-password"
                                type="password"
                                placeholder="Re-enter your password"
                                value={confirmPassword}
                                onChange={(e) => setConfirmPassword(e.target.value)}
                                minLength={8}
                                maxLength={128}
                                required
                            />
                        </>
                    )}

                    {error && <div className="login-error">{error}</div>}
                    {success && <div className="login-success">{success}</div>}

                    <button type="submit" disabled={submitting}>
                        {submitting
                            ? mode === "login"
                                ? "Signing in..."
                                : "Creating account..."
                            : mode === "login"
                              ? "Sign in"
                              : "Create account"}
                    </button>
                </form>

                <div className="login-mode-switch">
                    {mode === "login" ? (
                        <button
                            type="button"
                            className="login-link-button"
                            onClick={() => switchMode("register")}
                        >
                            Have an invitation token? Create account
                        </button>
                    ) : (
                        <button
                            type="button"
                            className="login-link-button"
                            onClick={() => switchMode("login")}
                        >
                            Already have an account? Sign in
                        </button>
                    )}
                </div>

                <p className="login-footer">
                    Secure documentation access for your organization.
                </p>
            </section>
        </main>
    );
}
