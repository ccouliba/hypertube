// Video service — all HTTP calls to /api/video (list, download, status, pause/resume, delete).
import apiClient from "@/api/axios"
import type { VideoResult } from "@/types/search.types"
import type { components } from "@/types/api"

export interface VideoListResponse {
  videos: VideoResult[]
  total: number
}

export interface DownloadPayload {
  title: string
  torrent_hash: string
  torrent_url: string
  year?: number
  rating?: number
  genres?: string[]
  synopsis?: string
  thumbnail?: string
  cover_image?: string
  provider?: string
}

export interface DownloadResponse {
  message: string
  video_id: number
  task_id: string
  video: {
    id: number
    title: string
    download_status: components["schemas"]["Video"]["download_status"]
    download_progress: number
    content_type: string
  }
}

export interface StatusResponse {
  video_id: number
  status: NonNullable<components["schemas"]["VideoStatus"]["status"]>
  progress: number
}

type DownloadActionResponse = components["schemas"]["DownloadActionResponse"]

const videoService = {
  startDownload: (contentType: string, payload: DownloadPayload): Promise<DownloadResponse> =>
    apiClient
      .post<DownloadResponse>("/api/video/download", payload, {
        params: { content_type: contentType },
      })
      .then((r) => r.data),

  getStatus: (contentType: string, videoId: number): Promise<StatusResponse> =>
    apiClient
      .get<StatusResponse>(`/api/video/${videoId}/status`, {
        params: { content_type: contentType },
      })
      .then((r) => r.data),

  pauseDownload: async (contentType: string, videoId: number): Promise<void> => {
    const { data } = await apiClient.post<DownloadActionResponse>(
      `/api/video/${videoId}/pause`,
      {},
      { params: { content_type: contentType } },
    )
    if (!data.success) throw new Error(data.message)
  },

  resumeDownload: async (contentType: string, videoId: number): Promise<void> => {
    const { data } = await apiClient.post<DownloadActionResponse>(
      `/api/video/${videoId}/resume`,
      {},
      { params: { content_type: contentType } },
    )
    if (!data.success) throw new Error(data.message)
  },

  deleteVideo: (contentType: string, videoId: number): Promise<void> =>
    apiClient
      .delete(`/api/video/${videoId}`, { params: { content_type: contentType } })
      .then(() => undefined),

  getAll: (): Promise<VideoListResponse> =>
    apiClient
      .get<VideoListResponse>("/api/video/", { params: { content_type: "all" } })
      .then((r) => r.data),

  getActiveDownloads: (): Promise<VideoListResponse> =>
    apiClient
      .get<VideoListResponse>("/api/video/active-downloads")
      .then((r) => r.data),
}

export default videoService
