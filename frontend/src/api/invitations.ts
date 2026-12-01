import { apiRequest } from "./client";
import type {
  Invitation,
  InvitationCreateRequest,
  InvitationCreateResponse,
} from "../types/invitation";

export async function getInvitations(): Promise<Invitation[]> {
  return apiRequest<Invitation[]>("/invitations");
}

export async function createInvitation(
  request: InvitationCreateRequest,
): Promise<InvitationCreateResponse> {
  return apiRequest<InvitationCreateResponse>("/invitations", {
    method: "POST",
    body: JSON.stringify(request),
  });
}
