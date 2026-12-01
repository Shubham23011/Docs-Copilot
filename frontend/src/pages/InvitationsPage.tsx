import { useEffect, useState, type FormEvent } from "react";

import { createInvitation, getInvitations } from "../api/invitations";
import { ApiError } from "../api/client";
import type {
  Invitation,
  InvitationCreateResponse,
} from "../types/invitation";

import "./InvitationsPage.css";

function getInvitationStatus(invitation: Invitation): {
  label: string;
  variant: "accepted" | "pending" | "expired";
} {
  if (invitation.accepted_at) {
    return { label: "Accepted", variant: "accepted" };
  }

  if (new Date(invitation.expires_at).getTime() <= Date.now()) {
    return { label: "Expired", variant: "expired" };
  }

  return { label: "Pending", variant: "pending" };
}

export default function InvitationsPage() {
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [createdInvite, setCreatedInvite] =
    useState<InvitationCreateResponse | null>(null);
  const [copiedField, setCopiedField] = useState<"token" | "link" | null>(null);

  async function loadInvitations() {
    try {
      const response = await getInvitations();
      setInvitations(response);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to load invitations.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function fetchInitialInvitations() {
      try {
        const response = await getInvitations();
        if (!cancelled) {
          setInvitations(response);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof ApiError
              ? err.message
              : "Unable to load invitations.",
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    fetchInitialInvitations();

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleInviteSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail || submitting) {
      return;
    }

    setError("");
    setSuccess("");
    setCopiedField(null);
    setSubmitting(true);

    try {
      const result = await createInvitation({ email: trimmedEmail });
      setCreatedInvite(result);
      setEmail("");
      setSuccess(`Invitation created for ${result.email}.`);
      await loadInvitations();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to create invitation.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCopy(value: string, field: "token" | "link") {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(field);
    } catch {
      setError("Unable to copy to clipboard. Copy it manually from the box.");
    }
  }

  const inviteLink = createdInvite
    ? `${window.location.origin}/?invite=${encodeURIComponent(createdInvite.invitation_token)}`
    : "";

  return (
    <main className="invitations-page">
      <header className="invitations-header">
        <div>
          <h1>Team Invitations</h1>
          <p>
            Invite colleagues to join your organization workspace and share
            their one-time sign-up token or link.
          </p>
        </div>

        <div className="invitation-count">
          {invitations.length} {invitations.length === 1 ? "invite" : "invites"}
        </div>
      </header>

      <section className="invite-card">
        <h2>Invite a team member</h2>
        <p>
          Enter the teammate&apos;s email address to generate an invitation
          token valid for registration.
        </p>

        <form onSubmit={handleInviteSubmit} className="invite-form">
          <input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="teammate@company.com"
            disabled={submitting}
            required
          />

          <button type="submit" disabled={submitting || !email.trim()}>
            {submitting ? "Creating invite..." : "Create invitation"}
          </button>
        </form>
      </section>

      {error && <div className="invitations-error">{error}</div>}
      {success && <div className="invitations-success">{success}</div>}

      {createdInvite && (
        <section className="created-invite-card">
          <div className="created-invite-header">
            <h3>Invitation ready for {createdInvite.email}</h3>
            <span>
              Expires {new Date(createdInvite.expires_at).toLocaleString()}
            </span>
          </div>

          <p className="created-invite-note">
            Share the invite link or token below. For security, the raw token is
            shown only once.
          </p>

          <div className="created-invite-row">
            <label>Direct sign-up link</label>
            <div className="created-invite-copy-group">
              <input type="text" readOnly value={inviteLink} />
              <button
                type="button"
                onClick={() => handleCopy(inviteLink, "link")}
              >
                {copiedField === "link" ? "Copied!" : "Copy link"}
              </button>
            </div>
          </div>

          <div className="created-invite-row">
            <label>Invitation token</label>
            <div className="created-invite-copy-group">
              <input
                type="text"
                readOnly
                value={createdInvite.invitation_token}
              />
              <button
                type="button"
                onClick={() =>
                  handleCopy(createdInvite.invitation_token, "token")
                }
              >
                {copiedField === "token" ? "Copied!" : "Copy token"}
              </button>
            </div>
          </div>
        </section>
      )}

      <section className="invitations-list-section">
        <div className="invitations-list-header">
          <h2>Sent invitations</h2>
          <span>{invitations.length} total</span>
        </div>

        {loading ? (
          <p className="invitations-muted">Loading invitations...</p>
        ) : invitations.length === 0 ? (
          <div className="invitations-empty">
            <h3>No invitations sent yet</h3>
            <p>Use the form above to invite your first workspace teammate.</p>
          </div>
        ) : (
          <div className="invitations-list">
            {invitations.map((invitation) => {
              const statusInfo = getInvitationStatus(invitation);
              return (
                <article className="invitation-item" key={invitation.id}>
                  <div className="invitation-info">
                    <h3>{invitation.email}</h3>
                    <div className="invitation-metadata">
                      <span>
                        Sent{" "}
                        {new Date(invitation.created_at).toLocaleDateString()}
                      </span>
                      <span>
                        Expires{" "}
                        {new Date(invitation.expires_at).toLocaleDateString()}
                      </span>
                      {invitation.accepted_at && (
                        <span>
                          Accepted{" "}
                          {new Date(
                            invitation.accepted_at,
                          ).toLocaleDateString()}
                        </span>
                      )}
                    </div>
                  </div>

                  <span
                    className={`invitation-status invitation-status-${statusInfo.variant}`}
                  >
                    {statusInfo.label}
                  </span>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </main>
  );
}
