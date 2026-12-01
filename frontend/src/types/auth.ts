export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface CurrentUser {
  id: string;
  email: string;
  organization_id: string;
  role?: string;
}

export interface UserRegisterRequest {
  invitation_token: string;
  password: string;
}

export interface UserRegisterResponse {
  id: string;
  organization_id: string;
  email: string;
  created_at: string;
}
