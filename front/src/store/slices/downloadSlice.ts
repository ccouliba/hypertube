// Downloads slice — Redux state for active downloads (start, poll, pause, resume, delete).
import { createSlice, createAsyncThunk, type PayloadAction } from "@reduxjs/toolkit"
import videoService, { type DownloadPayload } from "@/services/video.service"
import type { VideoResult } from "@/types/search.types"
import type { components } from "@/types/api"

export type DownloadStatus =
  | NonNullable<components["schemas"]["Video"]["download_status"]>
  | "queued"
  | "failed"

export interface DownloadEntry {
  hash: string
  contentType: string
  status: DownloadStatus
  progress: number
  videoId?: number
  error?: string
  video: VideoResult
}

interface DownloadsState {
  items: Record<string, DownloadEntry>
}

const initialState: DownloadsState = { items: {} }

const normalize = (
  status?: VideoResult["download_status"] | DownloadStatus | null,
): DownloadStatus => status ?? "not_downloaded"

export const startDownload = createAsyncThunk(
  "downloads/start",
  async (
    { contentType, payload, video }: { contentType: string; payload: DownloadPayload; video: VideoResult },
    { rejectWithValue }
  ) => {
    try {
      const result = await videoService.startDownload(contentType, payload)
      return { hash: payload.torrent_hash, contentType, video, result }
    } catch (err) {
      return rejectWithValue((err as Error).message)
    }
  }
)

export const pollStatus = createAsyncThunk(
  "downloads/poll",
  async (
    { contentType, videoId, hash }: { contentType: string; videoId: number; hash: string },
    { rejectWithValue },
  ) => {
    try {
      const result = await videoService.getStatus(contentType, videoId)
      return { hash, result }
    } catch (err) {
      return rejectWithValue((err as Error).message)
    }
  },
)

export const fetchActiveDownloads = createAsyncThunk(
  "downloads/fetchActive",
  async (_, { rejectWithValue }) => {
    try {
      const { videos } = await videoService.getActiveDownloads()
      return videos
    } catch (err) {
      return rejectWithValue((err as Error).message)
    }
  }
)

export const pauseDownload = createAsyncThunk(
  "downloads/pause",
  async (
    { contentType, videoId, hash }: { contentType: string; videoId: number; hash: string },
    { rejectWithValue },
  ) => {
    try {
      await videoService.pauseDownload(contentType, videoId)
      return hash
    } catch (err) {
      return rejectWithValue((err as Error).message)
    }
  },
)

export const resumeDownload = createAsyncThunk(
  "downloads/resume",
  async (
    { contentType, videoId, hash }: { contentType: string; videoId: number; hash: string },
    { rejectWithValue },
  ) => {
    try {
      await videoService.resumeDownload(contentType, videoId)
      return hash
    } catch (err) {
      return rejectWithValue((err as Error).message)
    }
  },
)

export const deleteVideo = createAsyncThunk(
  "downloads/delete",
  async (
    { contentType, videoId, hash }: { contentType: string; videoId: number; hash: string },
    { rejectWithValue }
  ) => {
    try {
      await videoService.deleteVideo(contentType, videoId)
      return hash
    } catch (err) {
      return rejectWithValue((err as Error).message)
    }
  }
)

export const cancelDownload = createAsyncThunk(
  "downloads/cancel",
  async (
    { contentType, videoId, hash }: { contentType: string; videoId: number; hash: string },
    { rejectWithValue },
  ) => {
    try {
      await videoService.cancelDownload(contentType, videoId)
      return hash
    } catch (err) {
      return rejectWithValue((err as Error).message)
    }
  },
)

const downloadSlice = createSlice({
  name: "downloads",
  initialState,
  reducers: {
    restoreDownload(state, action: PayloadAction<{ hash: string; contentType: string; video: VideoResult }>) {
      const { hash, contentType, video } = action.payload
      if (state.items[hash]) return
      state.items[hash] = {
        hash,
        contentType,
        status: normalize(video.download_status),
        progress: video.download_progress ?? 0,
        videoId: video.id ?? undefined,
        video,
      }
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(startDownload.pending, (state, action) => {
        const { contentType, payload, video } = action.meta.arg
        const hash = payload.torrent_hash
        state.items[hash] = { hash, contentType, status: "queued", progress: 0, video }
      })
      .addCase(fetchActiveDownloads.fulfilled, (state, action) => {
        for (const video of action.payload) {
          const hash = video.selected_torrent_hash
            ?? video.torrents?.[0]?.hash
            ?? (video.id != null ? `video:${video.id}` : null)
          if (!hash || state.items[hash]) continue
          state.items[hash] = {
            hash,
            contentType: video.content_type?.toLowerCase() ?? "movie",
            status: normalize(video.download_status),
            progress: video.download_progress ?? 0,
            videoId: video.id ?? undefined,
            video,
          }
        }
      })
      .addCase(startDownload.fulfilled, (state, action) => {
        const { hash, contentType, result } = action.payload
        state.items[hash] = {
          hash,
          contentType,
          status: normalize(result.status),
          progress: result.progress,
          videoId: result.id,
          video: {
            ...result.video,
            id: result.id,
            download_status: result.status,
            download_progress: result.progress,
          },
        }
      })
      .addCase(startDownload.rejected, (state, action) => {
        const hash = action.meta.arg.payload.torrent_hash
        if (state.items[hash]) {
          state.items[hash].status = "failed"
          state.items[hash].error = action.payload as string
        }
      })
      .addCase(pollStatus.fulfilled, (state, action) => {
        const { hash, result } = action.payload
        if (!state.items[hash]) return
        state.items[hash].status = normalize(result.status)
        state.items[hash].progress = result.progress ?? state.items[hash].progress
        state.items[hash].error = undefined
      })
      .addCase(pollStatus.rejected, (state, action) => {
        const { hash } = action.meta.arg
        if (state.items[hash]) {
          state.items[hash].error = action.payload as string
        }
      })
      .addCase(pauseDownload.fulfilled, (state, action) => {
        const hash = action.payload
        if (state.items[hash]) state.items[hash].status = "paused"
      })
      .addCase(pauseDownload.rejected, (state, action) => {
        const { hash } = action.meta.arg
        if (state.items[hash]) {
          state.items[hash].error = action.payload as string
        }
      })
      .addCase(resumeDownload.fulfilled, (state, action) => {
        const hash = action.payload
        if (state.items[hash]) state.items[hash].status = "downloading"
      })
      .addCase(resumeDownload.rejected, (state, action) => {
        const { hash } = action.meta.arg
        if (state.items[hash]) {
          state.items[hash].error = action.payload as string
        }
      })
      .addCase(deleteVideo.fulfilled, (state, action) => {
        delete state.items[action.payload]
      })
      .addCase(cancelDownload.pending, (state, action) => {
        const { hash } = action.meta.arg
        if (state.items[hash]) state.items[hash].error = undefined
      })
      .addCase(cancelDownload.fulfilled, (state, action) => {
        delete state.items[action.payload]
      })
      .addCase(cancelDownload.rejected, (state, action) => {
        const { hash } = action.meta.arg
        if (state.items[hash]) {
          state.items[hash].error = action.payload as string
        }
      })
  },
})

export const { restoreDownload } = downloadSlice.actions
export default downloadSlice.reducer
