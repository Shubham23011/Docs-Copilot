import { apiRequest, TOKEN_KEY } from "./client";
import type {
  LoginRequest,
  TokenResponse,
  CurrentUser,
  UserRegisterRequest,
  UserRegisterResponse,
} from "../types/auth";

export async function login(
  credentials: LoginRequest,
): Promise<TokenResponse> {
  const response = await apiRequest<TokenResponse>("/auth/login", {
    method: "POST",
    auth: false,
    body: JSON.stringify(credentials),
  });

  localStorage.setItem(TOKEN_KEY, response.access_token);

  return response;
}

export async function getCurrentUser(): Promise<CurrentUser> {
  return apiRequest<CurrentUser>("/auth/me");
}

export async function registerUser(
  payload: UserRegisterRequest,
): Promise<UserRegisterResponse> {
  return apiRequest<UserRegisterResponse>("/users", {
    method: "POST",
    auth: false,
    body: JSON.stringify(payload),
  });
}

export function logout(): void {
  localStorage.removeItem(TOKEN_KEY);
}
