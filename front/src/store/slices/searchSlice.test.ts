import { describe, expect, it } from "vitest"
import searchReducer, { fetchSearch, setPage } from "./searchSlice"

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

  it("updates only the requested tab and ignores stale search responses", () => {
    let state = searchReducer(undefined, { type: "init" })
    state = searchReducer(
      state,
      fetchSearch.pending("new-request", {
        tab: "movies",
        query: "query",
        page: 2,
        limit: 20,
      }),
    )
    state = searchReducer(
      state,
      fetchSearch.fulfilled(
        {
          movies: {
            results: [{ title: "Current movie", content_type: "movie", torrents: [] }],
            total_results: 1,
            total_pages: 1,
          },
          tv_shows: {
            results: [{ title: "Current show", content_type: "tv_show", torrents: [] }],
            total_results: 1,
            total_pages: 1,
          },
          page: 2,
          limit: 20,
          query: "query",
        },
        "new-request",
        { tab: "movies", query: "query", page: 2, limit: 20 },
      ),
    )
    state = searchReducer(
      state,
      fetchSearch.fulfilled(
        {
          movies: {
            results: [{ title: "Stale movie", content_type: "movie", torrents: [] }],
            total_results: 1,
            total_pages: 1,
          },
          tv_shows: { results: [], total_results: 0, total_pages: 0 },
          page: 1,
          limit: 20,
          query: "older query",
        },
        "old-request",
        { tab: "movies", query: "older query", page: 1, limit: 20 },
      ),
    )

    expect(state.movies[0]?.title).toBe("Current movie")
    expect(state.tv_shows).toEqual([])
    expect(state.pages.movies).toBe(2)
  })
})
