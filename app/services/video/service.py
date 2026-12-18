"""Abstract Video Service - Base business logic for video content"""
import logging
from flask import Response
from abc import ABC, abstractmethod
from typing import Callable, Optional, TypeVar
from app.services.video.models import (
    Video,
    ContentType,
    DownloadStatus,
)
from app.services.video.dao import VideoDAO
from app.services.streaming import StreamingService
from app.services.torrent import TorrentService, torrent_service as _torrent_service
from app.core.errors.handlers import DatabaseError, ServiceError
from app.core.errors.messages import ERROR_MESSAGES

LOGGER = logging.getLogger(__name__)
T = TypeVar("T")


class VideoService(ABC):
    """Abstract service providing common operations for video content"""

    def __init__(self, dao: VideoDAO):
        self.dao: VideoDAO = dao
        self.torrent_manager: TorrentService = _torrent_service
        self.streaming: StreamingService = StreamingService()
        LOGGER.info(f"{self.__class__.__name__}: initialized")

    def _call_dao(self, operation: Callable[[], T]) -> T:
        try:
            return operation()
        except DatabaseError as error:
            raise ServiceError(500, "Database error") from error
    
    @abstractmethod
    def get_content_type(self) -> ContentType:
        """Get content type for this service"""
        pass

    def get_by_id(self, video_id: int) -> Optional[Video]:
        """Get video by ID"""
        return self._call_dao(lambda: self.dao.get_by_id(video_id))
    
    def get_by_torrent_hash(self, torrent_hash: str) -> Optional[Video]:
        """Get video by torrent hash"""
        return self._call_dao(
            lambda: self.dao.get_by_torrent_hash(torrent_hash)
        )

    def get_by_torrent_hashes(self, torrent_hashes: list[str]) -> list[Video]:
        """Get videos matching any of the provided torrent hashes."""
        return self._call_dao(
            lambda: self.dao.get_by_torrent_hashes(torrent_hashes)
        )

    def get_by_title(self, title: str) -> list[Video]:
        """Get videos matching a title."""
        return self._call_dao(lambda: self.dao.get_by_title(title))

    def get_by_titles(self, titles: list[str]) -> list[Video]:
        """Get videos matching any of the provided titles."""
        return self._call_dao(lambda: self.dao.get_by_titles(titles))
        
    def get_all(self) -> list[dict]:
        """Get all videos as dictionaries"""
        videos = self._call_dao(lambda: self.dao.get_all())
        return [video.to_dict() for video in videos]

    def _get_video_or_raise(self, video_id: int) -> Video:
        """Get a video or raise the standard not-found error."""
        video: Optional[Video] = self._call_dao(
            lambda: self.dao.get_by_id(video_id)
        )
        if not video:
            raise ServiceError(404, ERROR_MESSAGES["VIDEO_NOT_FOUND"])
        return video

    @staticmethod
    def _validate_download_status_transition(
        video: Video,
        status: DownloadStatus,
    ) -> None:
        try:
            video.validate_download_status_transition(status)
        except ValueError as error:
            raise ServiceError(409, str(error)) from error

    def _update_download_state(
        self,
        video: Video,
        status: Optional[DownloadStatus],
        **data,
    ) -> Video:
        """Apply a domain status transition and persist download data."""
        if status is not None:
            self._validate_download_status_transition(video, status)
            video.transition_download_status(status)
        for key, value in data.items():
            setattr(video, key, value)
        return self._call_dao(lambda: self.dao.update(video))

    def update_download_progress(
        self,
        video_id: int,
        progress: float,
        status: Optional[DownloadStatus] = None
    ) -> Video:
        """
        Update download progress
        Args:
            video_id: Video ID
            progress: Progress percentage (0-100)
            status: Optional new download status
        Returns:
            Updated video
        """
        video = self._get_video_or_raise(video_id)
        return self._update_download_state(
            video,
            status,
            download_progress=progress,
        )
    
    def complete_download(
        self,
        video_id: int,
        file_path: str
    ) -> Video:
        """
        Mark download as completed
        Args:
            video_id: Video ID
            file_path: Path to downloaded file
        Returns:
            Updated video
        """
        video = self._get_video_or_raise(video_id)
        return self._update_download_state(
            video,
            DownloadStatus.COMPLETED,
            file_path=file_path,
            download_progress=100.0
        )
    
    def update(self, video_id: int, data: dict) -> Optional[dict]:
        """Update a video"""
        video: Optional[Video] = self._call_dao(
            lambda: self.dao.get_by_id(video_id)
        )
        if not video:
            return None
        updated_video: Optional[Video] = self._call_dao(
            lambda: self.dao.update(video, **data)
        )
        return updated_video.to_dict() if updated_video else None
    
    def delete(self, video_id: int) -> bool:
        """Delete a video"""
        video: Optional[Video] = self._call_dao(
            lambda: self.dao.get_by_id(video_id)
        )
        if not video:
            LOGGER.warning(f"{self.__class__.__name__}: Delete: video_id={video_id} not found (already deleted?)")
            return False
        LOGGER.info(f"{self.__class__.__name__}: Deleting video: video_id={video_id} title='{video.title}'")
        self._call_dao(lambda: self.dao.delete(video))
        return True

    def stop_download(self, video_id: int) -> bool:
        """Stop the torrent and remove its video record without deleting files."""
        video: Optional[Video] = self._call_dao(
            lambda: self.dao.get_by_id(video_id)
        )
        if not video or not video.selected_torrent_hash:
            return False
        if not self.torrent_manager.remove_download(
            video.selected_torrent_hash,
            delete_files=False,
        ):
            raise ServiceError(503, ERROR_MESSAGES["SERVICE_UNAVAILABLE"])
        self._call_dao(lambda: self.dao.delete(video))
        return True
    
    def get_downloaded(self) -> list[Video]:
        """Get all downloaded videos"""
        return self._call_dao(lambda: self.dao.get_downloaded())
    
    def get_statistics(self) -> dict:
        """Get statistics"""
        return self._call_dao(lambda: self.dao.get_statistics())

    def get_active_downloads(self) -> list[Video]:
        """Get videos that are currently downloading or paused.
        Used by the front-end to restore the Downloads panel after a full refresh.
        """
        return self._call_dao(lambda: self.dao.get_active_downloads())
    
    def start_download(self, data: dict) -> dict:
        """Start video download via Celery"""
        video_data: dict = {
            "title": data.get("title"),
            "year": data.get("year"),
            "rating": data.get("rating"),
            "genres": data.get("genres", []),
            "synopsis": data.get("synopsis"),
            "thumbnail": data.get("cover_image") or data.get("thumbnail"),
            "large_cover": data.get("cover_image"),
            "provider": "manual",
            "external_id": data.get("torrent_hash"),
            "torrents": [{"hash": data.get("torrent_hash"), "url": data.get("torrent_url")}],
            "selected_torrent_hash": data.get("torrent_hash"),
            "download_status": DownloadStatus.DOWNLOADING,
            "content_type": self.get_content_type(),
            "last_watched": None
        }
        video: Video = self._call_dao(
            lambda: self.dao.create(**video_data)
        )
        LOGGER.info(f"{self.__class__.__name__}: Starting download: content_type={self.get_content_type().value} title='{video.title}' hash={data.get('torrent_hash')} video_id={video.id}")
        from app.tasks.downloads import start_torrent_download
        try:
            task = start_torrent_download.delay(
                data.get("torrent_url"),
                data.get("torrent_hash"),
                video.id,
                self.get_content_type().value
            )
        except Exception as e:
            LOGGER.exception("%s: Failed to enqueue download task", self.__class__.__name__)
            self._call_dao(lambda: self.dao.delete(video))
            raise ServiceError(503, ERROR_MESSAGES["SERVICE_UNAVAILABLE"])
        return {
            "message": "Download started",
            "video_id": video.id,
            "task_id": task.id,
            "video": video.to_dict()
        }
    
    def pause_download(self, video_id: int) -> Optional[dict]:
        """Pause download"""
        video: Optional[Video] = self._call_dao(
            lambda: self.dao.get_by_id(video_id)
        )
        if not video or not video.selected_torrent_hash:
            return None
        self._validate_download_status_transition(video, DownloadStatus.PAUSED)
        success: bool = self.torrent_manager.pause_download(video.selected_torrent_hash)
        LOGGER.debug("%s: pause_download video_id=%s %s", self.__class__.__name__, video_id, "ok" if success else "failed")
        if success:
            self._update_download_state(video, DownloadStatus.PAUSED)
        return {"message": "Download paused" if success else "Failed to pause", "success": success}
    
    def resume_download(self, video_id: int) -> Optional[dict]:
        """Resume download"""
        video: Optional[Video] = self._call_dao(
            lambda: self.dao.get_by_id(video_id)
        )
        if not video or not video.selected_torrent_hash:
            return None
        self._validate_download_status_transition(video, DownloadStatus.DOWNLOADING)
        success: bool = self.torrent_manager.resume_download(video.selected_torrent_hash)
        if success:
            self._update_download_state(video, DownloadStatus.DOWNLOADING)
        return {
            "message": "Download resumed" if success else "Failed to resume",
            "success": success,
        }
    
    def get_file_path_for_streaming(self, video_id: int) -> str:
        """
        Validate that a video is ready for streaming and return its absolute file path.
        Raises:
            ServiceError 404: video not found, not in a streamable state, or file path unresolvable.
        """
        video: Video = self._get_video_or_raise(video_id)
        streamable_statuses: tuple = (DownloadStatus.DOWNLOADING, DownloadStatus.COMPLETED)
        if video.download_status not in streamable_statuses:
            raise ServiceError(404, ERROR_MESSAGES["VIDEO_NOT_STREAMABLE"])
        file_path: Optional[str] = video.file_path
        if not file_path and video.selected_torrent_hash:
            file_path = self.torrent_manager.get_video_file(video.selected_torrent_hash)
        if not file_path:
            raise ServiceError(404, ERROR_MESSAGES["VIDEO_FILE_NOT_FOUND"])
        return file_path

    def stream_video(
        self,
        video_id: int,
        range_header: Optional[str] = None
    ) -> Response:
        """
        Stream a video file via Flask (FFmpeg fallback for non-native formats).
        For native formats (mp4/webm/ogg), prefer the nginx X-Accel-Redirect path.
        Raises:
            ServiceError 404: video not found, not ready, or file missing.
            ServiceError 503: not enough data downloaded yet.
        """
        file_path: str = self.get_file_path_for_streaming(video_id)
        return self.streaming.stream(file_path, range_header)
