"""
Search Service - Business logic for movie and TV show search
Provides:
- Unified search across local DB and external providers
- Popular content discovery with DB enrichment
- Result pagination and sorting
"""
import json
import logging
import redis as _redis_lib
from app.services.video.models import (Video, DownloadStatus)
from app.services.video.movie.service import MovieService
from app.services.video.tv_show.service import TVShowService
from app.services.search.registry import provider_registry as Registry
from app.core.configs import PROVIDERS_CONFIG, REDIS_CONFIG
from app.core.errors.handlers import ServiceError

LOGGER = logging.getLogger(__name__)
MAX_TOTAL: int = int(PROVIDERS_CONFIG["pagination"]["max_total_results"])
_POPULAR_CACHE_KEY: str = "hypertube:popular:v2"
_POPULAR_CACHE_TTL: int = int(PROVIDERS_CONFIG["cache"]["ttl"])
_cache = _redis_lib.Redis.from_url(
    REDIS_CONFIG["base_url"] + str(REDIS_CONFIG["db"]["search_cache"]),  # DB 4: search popular cache
    decode_responses=True,
    socket_connect_timeout=2,
)


class SearchService:
    """Service for video search across local DB and external providers"""
    
    def __init__(self):
        self.movie_service: MovieService = MovieService()
        self.tvshow_service: TVShowService = TVShowService()
        self.provider_registry = Registry
        LOGGER.info(f"{self.__class__.__name__}: initialized")
    
    def _find_video_in_db(
        self,
        external_result: dict
    ) -> Video | None:
        """
        Find a video in DB by torrent hash (primary) or title (fallback)
        Returns the Video object if found, None otherwise
        """
        service: MovieService | TVShowService = (
            self.movie_service 
            if external_result.get("content_type") == "movie"
            else self.tvshow_service
        )
        if external_result.get("torrents"):
            for torrent in external_result["torrents"]:
                if torrent_hash := torrent.get("hash"):
                    if video := service.get_by_torrent_hash(torrent_hash):
                        return video
        videos: list[Video] = service.dao.get_by_title(external_result["title"])
        return videos[0] if videos else None
        
    def get_popular(
        self,
        page: int = 1,
        limit: int = MAX_TOTAL
    ) -> dict:
        """
        Get popular movies and TV shows separately
        This ensures equal distribution between movies and TV shows
        """
        movies_raw: list[dict]
        tvshows_raw: list[dict]
        try:
            cached = _cache.get(_POPULAR_CACHE_KEY)
        except Exception:
            cached = None
        if cached:
            LOGGER.debug("get_popular: cache hit")
            payload = json.loads(cached)
            movies_raw = payload["movies"]
            tvshows_raw = payload["tv_shows"]
        else:
            LOGGER.debug("get_popular: cache miss — fetching from providers")
            movies_raw = self.provider_registry.get_movies_only(
                sort_by="rating",
                order="desc",
                limit=MAX_TOTAL
            )
            tvshows_raw = self.provider_registry.get_tvshows_only(
                sort_by="download_count",
                order="desc",
                limit=MAX_TOTAL
            )
            try:
                _cache.setex(
                    _POPULAR_CACHE_KEY,
                    _POPULAR_CACHE_TTL,
                    json.dumps({"movies": movies_raw, "tv_shows": tvshows_raw}),
                )
                LOGGER.debug("get_popular: results cached (TTL=%ds)", _POPULAR_CACHE_TTL)
            except Exception as exc:
                LOGGER.warning("get_popular: could not write to cache: %s", exc)
        for result in movies_raw:
            if video := self._find_video_in_db(result):
                self._enrich_with_db_data(result, video)
            else:
                result.update({
                    "downloaded": False,
                    "download_status": "not_downloaded"
                })
        for result in tvshows_raw:
            if video := self._find_video_in_db(result):
                self._enrich_with_db_data(result, video)
            else:
                result.update({
                    "downloaded": False,
                    "download_status": "not_downloaded"
                })
        movies_raw.sort(
            key=lambda x: (
                not x.get("downloaded", False),
                -(x.get("rating") or 0)
            )
        )
        tvshows_raw.sort(
            key=lambda x: (
                not x.get("downloaded", False),
                -(x.get("download_count") or 0)
            )
        )
        return {
            "movies": self._paginate_results(movies_raw, page, limit),
            "tv_shows": self._paginate_results(tvshows_raw, page, limit),
            "page": page,
            "limit": limit,
            "query": ""
        }
    
    def _enrich_with_db_data(
        self,
        result: dict,
        video: Video
    ) -> dict:
        """Enrich external result with local DB information"""
        result.update({
            "id": video.id,
            "downloaded": video.download_status == DownloadStatus.COMPLETED,
            "download_status": video.download_status.value if hasattr(video.download_status, 'value') else str(video.download_status),
            "download_progress": video.download_progress,
            "file_path": video.file_path,
            "provider": "local"
        })
        return result

    def _enrich_results_from_db(self, results: list[dict]) -> None:
        """Enrich results with one hash query and one title query per type."""
        for content_type, service in (
            ("movie", self.movie_service),
            ("tv_show", self.tvshow_service),
        ):
            typed_results = [
                result for result in results
                if result.get("content_type") == content_type
            ]
            if not typed_results:
                continue
            hashes = [
                torrent.get("hash")
                for result in typed_results
                for torrent in result.get("torrents", [])
                if torrent.get("hash")
            ]
            videos_by_hash = {
                video.selected_torrent_hash: video
                for video in service.dao.get_by_torrent_hashes(hashes)
            }
            title_videos = service.dao.get_by_titles(
                [result.get("title", "") for result in typed_results]
            )
            for result in typed_results:
                video = next(
                    (
                        videos_by_hash[torrent["hash"]]
                        for torrent in result.get("torrents", [])
                        if torrent.get("hash") in videos_by_hash
                    ),
                    None,
                )
                if video is None:
                    result_title = result.get("title", "").lower()
                    video = next(
                        (
                            candidate for candidate in title_videos
                            if result_title in candidate.title.lower()
                        ),
                        None,
                    )
                if video:
                    self._enrich_with_db_data(result, video)
                else:
                    result.update({
                        "downloaded": False,
                        "download_status": "not_downloaded",
                    })
    
    def _paginate_results(
        self,
        results: list[dict],
        page: int,
        limit: int
    ) -> dict:
        """Helper method to paginate a list of results"""
        total: int = len(results)
        start: int = (page - 1) * limit
        end: int = start + limit
        return {
            "results": results[start:end],
            "total_results": total,
            "total_pages": (total + limit - 1) // limit
        }
    
    def unified_search(
        self,
        query: str,
        page: int,
        limit: int
    ) -> dict:
        """
        Unified search combining local DB and external providers
        If query is empty: returns popular movies
        If query provided: search and sort by title
        Strategy:
        1. Fetch external results (sorted by rating)
        2. Enrich each result with DB data if movie exists locally
        3. Sort: downloaded movies first, then by title (alphabetically)
        4. Paginate
        """
        if not query or query.strip() == "":
            return self.get_popular(page, limit)
        if len(query.strip()) < 2:
            raise ServiceError(400, "Search query must contain at least 2 characters")
        LOGGER.info(f"SearchService: Search query='{query}' page={page} limit={limit}")
        fetch_limit: int = min(MAX_TOTAL, limit * 4)
        external_data: dict = self.provider_registry.search_all(
            query, 
            sort_by="rating", 
            order="desc", 
            page=1, 
            limit=fetch_limit
        )
        results: list[dict] = external_data["results"]
        self._enrich_results_from_db(results)
        results.sort(
            key=lambda x: (
                not x.get("downloaded", False),
                x.get("title", "").lower()
            )
        )
        movies: list[dict] = [
            result for result in results
            if result.get("content_type") == "movie"
        ]
        tv_shows: list[dict] = [
            result for result in results
            if result.get("content_type") == "tv_show"
        ]
        return {
            "movies": self._paginate_results(movies, page, limit),
            "tv_shows": self._paginate_results(tv_shows, page, limit),
            "page": page,
            "limit": limit,
            "query": query
        }
