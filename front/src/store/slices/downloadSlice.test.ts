import { describe, expect, it } from "vitest"
import downloadReducer, {
  pollStatus,
  restoreDownload,
} from "./downloadSlice"
import type { VideoResult } from "@/types/search.types"

const video: VideoResult = {
  id: 42,
  title: "Test movie",
  content_type: "movie",
  torrents: [{ hash: "abc", url: "magnet:?xt=test" }],
  download_status: "downloading",
  download_progress: 10,
}

describe("downloads slice", () => {
  it("restores an active download", () => {
    const state = downloadReducer(
      undefined,
      restoreDownload({
        hash: "abc",
        contentType: "movie",
        video,
      }),
    )

    expect(state.items.abc.status).toBe("downloading")
    expect(state.items.abc.progress).toBe(10)
  })

  it("records polling failures without repeating a completed state", () => {
    let state = downloadReducer(
      undefined,
      restoreDownload({
        hash: "abc",
        contentType: "movie",
        video,
      }),
    )
    state = downloadReducer(
      state,
      pollStatus.rejected(
        new Error("Network unavailable"),
        "request-id",
        { contentType: "movie", videoId: 42, hash: "abc" },
        "Network unavailable",
      ),
    )

    expect(state.items.abc.status).toBe("error")
    expect(state.items.abc.error).toBe("Network unavailable")
  })
})
