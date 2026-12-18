import { useState } from "react"
import { useAppDispatch, useAppSelector } from "@/hooks/useAppStore"
import {
  cancelDownload,
  pauseDownload,
  resumeDownload,
  type DownloadEntry,
} from "@/store/slices/downloadSlice"

export const useDownloadsController = () => {
  const dispatch = useAppDispatch()
  const entries = useAppSelector((state) =>
    Object.values(state.downloads.items).filter((entry) => entry.status !== "completed")
  )
  const [modalVideo, setModalVideo] = useState<DownloadEntry["video"] | null>(null)

  const pause = (entry: DownloadEntry) => {
    if (entry.videoId) {
      dispatch(pauseDownload({
        contentType: entry.contentType,
        videoId: entry.videoId,
        hash: entry.hash,
      }))
    }
  }

  const resume = (entry: DownloadEntry) => {
    if (entry.videoId) {
      dispatch(resumeDownload({
        contentType: entry.contentType,
        videoId: entry.videoId,
        hash: entry.hash,
      }))
    }
  }

  const stop = (entry: DownloadEntry) => {
    if (entry.videoId) {
      dispatch(cancelDownload({
        contentType: entry.contentType,
        videoId: entry.videoId,
        hash: entry.hash,
      }))
    }
  }

  return {
    entries,
    modalVideo,
    setModalVideo,
    pause,
    resume,
    stop,
  }
}
