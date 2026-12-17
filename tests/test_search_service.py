import pytest
import json
from app.services.video.models import DownloadStatus

pytestmark = [pytest.mark.search, pytest.mark.integration]


class TestSearchServicePopular:

    def test_popular_returns_structure(self, search_service, mock_provider_registry):
        mock_provider_registry.get_movies_only.return_value = []
        mock_provider_registry.get_tvshows_only.return_value = []
        result = search_service.get_popular(page=1, limit=10)
        assert "movies" in result and "tv_shows" in result

    def test_popular_with_movies(self, search_service, mock_provider_registry, search_result_movie):
        mock_provider_registry.get_movies_only.return_value = [search_result_movie]
        mock_provider_registry.get_tvshows_only.return_value = []
        result = search_service.get_popular(page=1, limit=10)
        assert len(result["movies"]["results"]) > 0

    def test_popular_with_tvshows(self, search_service, mock_provider_registry, search_result_tvshow):
        mock_provider_registry.get_movies_only.return_value = []
        mock_provider_registry.get_tvshows_only.return_value = [search_result_tvshow]
        result = search_service.get_popular(page=1, limit=10)
        assert len(result["tv_shows"]["results"]) > 0

    def test_popular_pagination(self, search_service, mock_provider_registry, search_result_movie):
        movies = [
            {**search_result_movie, "title": f"Movie {index:02d}", "rating": index}
            for index in range(25)
        ]
        mock_provider_registry.get_movies_only.return_value = movies
        mock_provider_registry.get_tvshows_only.return_value = []
        result = search_service.get_popular(page=2, limit=10)
        assert result["movies"]["total_results"] == 25
        assert result["movies"]["total_pages"] == 3
        assert [movie["title"] for movie in result["movies"]["results"]] == [
            f"Movie {index:02d}" for index in range(14, 4, -1)
        ]

    def test_popular_cache_hit(self, search_service, mock_redis, mock_provider_registry, search_result_movie):
        cache_data = {"movies": [search_result_movie], "tv_shows": []}
        mock_redis.get.return_value = json.dumps(cache_data)
        result = search_service.get_popular(page=1, limit=10)
        assert len(result["movies"]["results"]) > 0

    @pytest.mark.parametrize("page,limit", [(1, 10), (2, 20), (1, 50)])
    def test_popular_pagination_params(self, search_service, mock_provider_registry, page, limit):
        mock_provider_registry.get_movies_only.return_value = []
        mock_provider_registry.get_tvshows_only.return_value = []
        result = search_service.get_popular(page=page, limit=limit)
        assert result["page"] == page and result["limit"] == limit


class TestSearchServiceEnrichment:

    def test_enrich_downloaded_video(self, search_service, search_result_movie, movie_service, db_session, movie_data):
        movie = movie_service.dao.create(**movie_data)
        movie.download_status = DownloadStatus.COMPLETED
        db_session.add(movie)
        db_session.commit()
        result = search_result_movie.copy()
        result["selected_torrent_hash"] = movie_data["selected_torrent_hash"]
        result["content_type"] = "movie"
        video = movie_service.dao.get_by_torrent_hash(movie_data["selected_torrent_hash"])
        search_service._enrich_with_db_data(result, video)
        assert result["downloaded"] is True

    def test_find_video_by_hash(self, search_service, movie_service, db_session, movie_data, search_result_movie):
        movie = movie_service.dao.create(**movie_data)
        db_session.commit()
        external_result = search_result_movie.copy()
        external_result["content_type"] = "movie"
        external_result["torrents"] = [{"hash": movie_data["selected_torrent_hash"]}]
        video = search_service._find_video_in_db(external_result)
        assert video is not None and video.id == movie.id

    def test_find_video_by_title(self, search_service, movie_service, db_session, movie_data):
        movie = movie_service.dao.create(**movie_data)
        db_session.commit()
        external_result = {"title": movie_data["title"], "content_type": "movie", "torrents": []}
        video = search_service._find_video_in_db(external_result)
        assert video is not None and video.title == movie_data["title"]

    def test_find_video_not_in_db(self, search_service, search_result_movie):
        external_result = search_result_movie.copy()
        external_result["content_type"] = "movie"
        video = search_service._find_video_in_db(external_result)
        assert video is None


class TestSearchServiceUnifiedSearch:

    def test_search_empty_query_returns_popular(self, search_service, mock_provider_registry):
        mock_provider_registry.get_movies_only.return_value = []
        mock_provider_registry.get_tvshows_only.return_value = []
        result = search_service.unified_search("", page=1, limit=10)
        assert "movies" in result and "tv_shows" in result

    def test_search_with_query(self, search_service, mock_provider_registry, search_result_movie):
        mock_provider_registry.search_all.return_value = {
            "results": [search_result_movie.copy()],
            "total_results": 1,
            "total_pages": 1,
        }
        result = search_service.unified_search("Inception", page=1, limit=10)
        assert result["query"] == "Inception"
        assert result["movies"]["total_results"] == 1
        assert result["movies"]["results"][0]["title"] == "Inception"
        assert result["tv_shows"]["results"] == []
        mock_provider_registry.search_all.assert_called_once_with(
            "Inception",
            sort_by="rating",
            order="desc",
            page=1,
            limit=40,
        )

    def test_search_short_query_error(self, search_service):
        from app.core.errors.handlers import ServiceError
        with pytest.raises(ServiceError) as exc:
            search_service.unified_search("a", page=1, limit=10)
        assert exc.value.status_code == 400

    @pytest.mark.parametrize("query", ["Inception", "Breaking Bad", "The Matrix"])
    def test_search_various_queries(self, search_service, mock_provider_registry, query):
        mock_provider_registry.search_all.return_value = {
            "results": [],
            "total_results": 0,
            "total_pages": 0,
        }
        result = search_service.unified_search(query, page=1, limit=10)
        assert result["query"] == query
        assert result["movies"]["results"] == []
        assert result["tv_shows"]["results"] == []
        mock_provider_registry.search_all.assert_called_once_with(
            query,
            sort_by="rating",
            order="desc",
            page=1,
            limit=40,
        )

    def test_search_pagination(self, search_service, mock_provider_registry, search_result_movie):
        movies = [
            {**search_result_movie, "title": f"Movie {index:02d}"}
            for index in range(25)
        ]
        mock_provider_registry.search_all.return_value = {
            "results": movies,
            "total_results": len(movies),
            "total_pages": 1,
        }
        result = search_service.unified_search("test", page=2, limit=10)
        assert result["movies"]["total_results"] == 25
        assert result["movies"]["total_pages"] == 3
        assert [movie["title"] for movie in result["movies"]["results"]] == [
            f"Movie {index:02d}" for index in range(10, 20)
        ]
        mock_provider_registry.search_all.assert_called_once_with(
            "test",
            sort_by="rating",
            order="desc",
            page=1,
            limit=40,
        )


class TestSearchServiceEdgeCases:

    def test_unicode_query(self, search_service, mock_provider_registry):
        mock_provider_registry.search_all.return_value = {
            "results": [],
            "total_results": 0,
            "total_pages": 0,
        }
        result = search_service.unified_search("Amélie", page=1, limit=10)
        assert result["query"] == "Amélie"
        mock_provider_registry.search_all.assert_called_once_with(
            "Amélie",
            sort_by="rating",
            order="desc",
            page=1,
            limit=40,
        )

    def test_special_characters_query(self, search_service, mock_provider_registry):
        query = "'; DROP TABLE videos; --"
        mock_provider_registry.search_all.return_value = {
            "results": [],
            "total_results": 0,
            "total_pages": 0,
        }
        result = search_service.unified_search(query, page=1, limit=10)
        assert result["query"] == query
        mock_provider_registry.search_all.assert_called_once_with(
            query,
            sort_by="rating",
            order="desc",
            page=1,
            limit=40,
        )

    def test_popular_redis_error(self, search_service, mock_redis, mock_provider_registry):
        mock_redis.get.side_effect = Exception("Redis error")
        mock_provider_registry.get_movies_only.return_value = []
        mock_provider_registry.get_tvshows_only.return_value = []
        result = search_service.get_popular(page=1, limit=10)
        assert result["movies"]["results"] == []
        assert result["tv_shows"]["results"] == []

    def test_paginate_empty_list(self, search_service):
        result = search_service._paginate_results([], page=1, limit=10)
        assert result["results"] == [] and result["total_results"] == 0

    def test_paginate_single_page(self, search_service, search_result_movie):
        movies = [search_result_movie.copy() for _ in range(5)]
        result = search_service._paginate_results(movies, page=1, limit=10)
        assert len(result["results"]) == 5
        assert result["total_results"] == 5
        assert result["total_pages"] == 1
