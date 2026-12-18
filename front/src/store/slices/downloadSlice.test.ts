import { describe, expect, it } from "vitest"
import downloadReducer, {
  cancelDownload,
  pollStatus,
  restoreDownload,
  startDownload,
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

  it("keeps the backend status when a status poll fails", () => {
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

    expect(state.items.abc.status).toBe("downloading")
    expect(state.items.abc.error).toBe("Network unavailable")
  })

  it("uses the created resource representation and removes it when cancelled", () => {
    const args = {
      contentType: "movie",
      payload: {
        title: "Test movie",
        torrent_hash: "abc",
        torrent_url: "magnet:?xt=test",
      },
      video,
    }
    let state = downloadReducer(
      undefined,
      startDownload.fulfilled(
        {
          hash: "abc",
          contentType: "movie",
          video,
          result: {
            id: 43,
            content_type: "movie",
            status: "downloading",
            progress: 5,
            video: { ...video, id: 43 },
          },
        },
        "request-id",
        args,
      ),
    )

    expect(state.items.abc.videoId).toBe(43)
    expect(state.items.abc.progress).toBe(5)

    state = downloadReducer(
      state,
      cancelDownload.fulfilled("abc", "cancel-id", {
        contentType: "movie",
        videoId: 43,
        hash: "abc",
      }),
    )

    expect(state.items.abc).toBeUndefined()
  })

  it("keeps a download visible when the server cannot cancel it", () => {
    const state = downloadReducer(
      {
        items: {
          abc: {
            hash: "abc",
            contentType: "movie",
            status: "downloading",
            progress: 10,
            videoId: 42,
            video,
          },
        },
      },
      cancelDownload.rejected(
        new Error("Torrent service unavailable"),
        "cancel-id",
        { contentType: "movie", videoId: 42, hash: "abc" },
        "Torrent service unavailable",
      ),
    )

    expect(state.items.abc.status).toBe("downloading")
    expect(state.items.abc.error).toBe("Torrent service unavailable")
  })
})
