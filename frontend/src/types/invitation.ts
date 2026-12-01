export interface InvitationCreateRequest {
  email: string;
}

export interface InvitationCreateResponse {
  id: string;
  email: string;
  expires_at: string;
  invitation_token: string;
}

export interface Invitation {
  id: string;
  organization_id: string;
  email: string;
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
}
