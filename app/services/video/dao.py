"""Abstract Video DAO - Base data access for all video content"""
import os
import logging
from typing import (Optional, Type)
from datetime import (datetime, timedelta)
from abc import ABC
from sqlalchemy import func, or_, select
from app.db.session import db
from app.db.dao import commit_or_raise
from app.services.video.models import (
    Video,
    DownloadStatus
)

LOGGER: logging.Logger = logging.getLogger(__name__)

class VideoDAO(ABC):
    """Abstract DAO providing common operations for video content"""
    
    def __init__(self, model_class: Type[Video]):
        """
        Initialize DAO with specific video model class
        Args:
            model_class: Movie or TVShow model class
        """
        self.model_class: Type[Video] = model_class
            
    def create(self, **kwargs) -> Video:
        """
        Create new video
        Args:
            **kwargs: Video attributes
        Returns:
            Created video instance
        """
        video: Video = self.model_class(**kwargs)
        db.session.add(video)
        commit_or_raise("VideoDAO.create")
        return video

    def get_by_id(self, video_id: int) -> Optional[Video]:
        """Get video by ID"""
        return db.session.get(self.model_class, video_id)
    
    def get_by_torrent_hash(self, torrent_hash: str) -> Optional[Video]:
        """Get video by torrent hash"""
        statement = select(self.model_class).where(
            self.model_class.selected_torrent_hash == torrent_hash
        )
        return db.session.scalar(statement)

    def get_by_torrent_hashes(self, torrent_hashes: list[str]) -> list[Video]:
        """Get videos matching any of the provided torrent hashes."""
        if not torrent_hashes:
            return []
        statement = select(self.model_class).where(
            self.model_class.selected_torrent_hash.in_(torrent_hashes)
        )
        return list(db.session.scalars(statement).all())
    
    def get_by_title(self, title: str) -> list[Video]:
        """Get videos by title (case-insensitive partial match)"""
        statement = select(self.model_class).where(
            self.model_class.title.ilike(f"%{title}%")
        )
        return list(db.session.scalars(statement).all())

    def get_by_titles(self, titles: list[str]) -> list[Video]:
        """Get videos matching any of the provided titles in one query."""
        titles = [title for title in titles if title]
        if not titles:
            return []
        statement = select(self.model_class).where(
            or_(*(self.model_class.title.ilike(f"%{title}%") for title in titles))
        )
        return list(db.session.scalars(statement).all())
    
    def get_all(self) -> list[Video]:
        """Get all videos of this type"""
        statement = select(self.model_class)
        return list(db.session.scalars(statement).all())
    
    def update(self, video: Video, **kwargs) -> Video:
        """
        Update video attributes
        Args:
            video: Video instance to update
            **kwargs: Attributes to update
        Returns:
            Updated video instance
        """
        for key, value in kwargs.items():
            if hasattr(video, key):
                setattr(video, key, value)
        commit_or_raise("VideoDAO.update")
        return video
    
    def delete(self, video: Video) -> None:
        """
        Delete video from database
        Args:
            video: Video instance to delete
        """
        db.session.delete(video)
        commit_or_raise("VideoDAO.delete")
    
    def get_downloaded(self) -> list[Video]:
        """Get all completed downloads"""
        statement = select(self.model_class).where(
            self.model_class.download_status == DownloadStatus.COMPLETED
        )
        return list(db.session.scalars(statement).all())
    
    def get_active_downloads(self) -> list[Video]:
        """Get all downloads that have not completed yet."""
        statement = select(self.model_class).where(
            self.model_class.download_status.in_(
                (
                    DownloadStatus.DOWNLOADING,
                    DownloadStatus.PAUSED,
                    DownloadStatus.ERROR,
                )
            )
        )
        return list(db.session.scalars(statement).all())

    def get_statistics(self) -> dict:
        """Get download statistics for this video type."""
        total: int = db.session.scalar(
            select(func.count()).select_from(self.model_class)
        )
        downloaded: int = db.session.scalar(
            select(func.count())
            .select_from(self.model_class)
            .where(self.model_class.download_status == DownloadStatus.COMPLETED)
        )
        downloading: int = db.session.scalar(
            select(func.count())
            .select_from(self.model_class)
            .where(self.model_class.download_status == DownloadStatus.DOWNLOADING)
        )
        return {
            "total": total,
            "downloaded": downloaded,
            "downloading": downloading,
            "not_downloaded": total - downloaded - downloading,
        }
    
    def cleanup_old_videos(self, days: int = 30) -> int:
        """Delete videos not watched for specified days and their files"""        
        cutoff_date: datetime = datetime.utcnow() - timedelta(days=days)
        statement = select(self.model_class).where(
            or_(
                self.model_class.last_watched.is_(None),
                self.model_class.last_watched < cutoff_date
            )
        )
        old_videos: list[Video] = list(db.session.scalars(statement).all())
        count: int = 0
        for video in old_videos:
            if video.file_path and os.path.exists(video.file_path):
                try:
                    os.remove(video.file_path)
                except OSError as e:
                    LOGGER.warning(f"VideoDAO.cleanup_old_videos: could not delete file {video.file_path}: {e}")
            db.session.delete(video)
            count += 1
        commit_or_raise("VideoDAO.cleanup_old_videos")
        return count
