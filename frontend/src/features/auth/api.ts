import { api } from "@/lib/api/client";
import type { ProfileUpdate, RegisterBody, TokenPair, UserProfile } from "@/lib/api/types";

export const authApi = {
  register: (body: RegisterBody) =>
    api<UserProfile>("/api/v1/auth/register", { method: "POST", body, auth: false }),
  signIn: (email: string, password: string) =>
    api<TokenPair>("/api/v1/auth/sign-in", {
      method: "POST",
      body: { email, password },
      auth: false,
    }),
  signOut: (refresh_token: string) =>
    api<undefined>("/api/v1/auth/sign-out", {
      method: "POST",
      body: { refresh_token },
      auth: false,
    }),
  currencySuggestion: (country?: string) =>
    api<{ currency: string }>("/api/v1/auth/currency-suggestion", {
      query: { country },
      auth: false,
    }),
  requestReset: (email: string) =>
    api<{ detail: string }>("/api/v1/auth/password-reset/request", {
      method: "POST",
      body: { email },
      auth: false,
    }),
  completeReset: (token: string, new_password: string) =>
    api<undefined>("/api/v1/auth/password-reset/complete", {
      method: "POST",
      body: { token, new_password },
      auth: false,
    }),
  me: () => api<UserProfile>("/api/v1/users/me"),
  updateMe: (body: ProfileUpdate) =>
    api<UserProfile>("/api/v1/users/me", { method: "PATCH", body }),
  changePassword: (current_password: string, new_password: string) =>
    api<undefined>("/api/v1/users/me/password", {
      method: "POST",
      body: { current_password, new_password },
    }),
  deleteMe: (password: string) =>
    api<undefined>("/api/v1/users/me/deletion", { method: "POST", body: { password } }),
};
