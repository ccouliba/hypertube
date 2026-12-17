import { describe, expect, it } from "vitest"
import authReducer, { logoutAsync } from "./authSlice"

describe("auth slice", () => {
  it("clears local authentication state after logout", () => {
    const authenticated = {
      user: {
        id: 1,
        username: "alice",
        email: "alice@example.com",
        firstname: "Alice",
        lastname: "Doe",
        language: "en",
        profile_picture: "default.png",
      },
      token: "token",
      isAuthenticated: true,
      bootstrapping: false,
      loading: false,
      error: null,
    }
    const state = authReducer(
      authenticated,
      logoutAsync.fulfilled(undefined, "request-id"),
    )

    expect(state.user).toBeNull()
    expect(state.token).toBeNull()
    expect(state.isAuthenticated).toBe(false)
  })
})
