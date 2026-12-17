import { describe, expect, it } from "vitest"
import searchReducer, { setPage } from "./searchSlice"

describe("search slice", () => {
  it("keeps pagination independent per tab", () => {
    let state = searchReducer(undefined, { type: "init" })
    state = searchReducer(
      state,
      setPage({ tab: "movies", page: 3 }),
    )
    state = searchReducer(
      state,
      setPage({ tab: "tv_shows", page: 1 }),
    )

    expect(state.pages).toEqual({
      movies: 3,
      tv_shows: 1,
      my_list: 1,
    })
  })
})
