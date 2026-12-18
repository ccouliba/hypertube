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

export type DownloadResponse = components["schemas"]["DownloadResource"]
export type StatusResponse = components["schemas"]["DownloadResource"]
type DownloadCollectionResponse = components["schemas"]["DownloadCollection"]
type DownloadStateUpdate = components["schemas"]["DownloadStateUpdate"]

const updateDownloadStatus = (
  contentType: string,
  videoId: number,
  status: DownloadStateUpdate["status"],
): Promise<void> =>
  apiClient
    .patch<DownloadResponse>(
      `/api/video/downloads/${videoId}`,
      { status },
      { params: { content_type: contentType } },
    )
    .then(() => undefined)

const videoService = {
  startDownload: (contentType: string, payload: DownloadPayload): Promise<DownloadResponse> =>
    apiClient
      .post<DownloadResponse>("/api/video/downloads", payload, {
        params: { content_type: contentType },
      })
      .then((r) => r.data),

  getStatus: (contentType: string, videoId: number): Promise<StatusResponse> =>
    apiClient
      .get<StatusResponse>(`/api/video/downloads/${videoId}`, {
        params: { content_type: contentType },
      })
      .then((r) => r.data),

  pauseDownload: (contentType: string, videoId: number): Promise<void> =>
    updateDownloadStatus(contentType, videoId, "paused"),

  resumeDownload: (contentType: string, videoId: number): Promise<void> =>
    updateDownloadStatus(contentType, videoId, "downloading"),

  cancelDownload: (contentType: string, videoId: number): Promise<void> =>
    apiClient
      .delete(`/api/video/downloads/${videoId}`, {
        params: { content_type: contentType },
      })
      .then(() => undefined),

  deleteVideo: (contentType: string, videoId: number): Promise<void> =>
    apiClient
      .delete(`/api/video/${videoId}`, { params: { content_type: contentType } })
      .then(() => undefined),

  getAll: (): Promise<VideoListResponse> =>
    apiClient
      .get<VideoListResponse>("/api/video/", { params: { content_type: "all" } })
      .then((r) => r.data),

  getActiveDownloads: async (): Promise<VideoListResponse> => {
    const { data } = await apiClient.get<DownloadCollectionResponse>(
      "/api/video/downloads",
    )
    return {
      videos: data.downloads.map(({ id, status, progress, video }) => ({
        ...video,
        id,
        download_status: status,
        download_progress: progress,
      })),
      total: data.total,
    }
  },
}

export default videoService
