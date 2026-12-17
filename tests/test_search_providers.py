from unittest.mock import Mock

import pytest
import requests

from app.services.search.providers import base
from app.services.search.providers import EZTV_provider, TMDb_provider, YTS_provider
from app.services.search.providers.TMDb_provider import TMDbProvider
from app.services.search.registry import ProviderRegistry


pytestmark = [pytest.mark.search, pytest.mark.unit]


class TestYTSProvider:

    def test_search_formats_movie_and_sends_query_parameters(self, monkeypatch):
        monkeypatch.setenv("USER_AGENT", "pytest-agent")
        response = Mock()
        response.json.return_value = {
            "status": "ok",
            "data": {
                "movies": [
                    {
                        "id": 101,
                        "title": "Arrival",
                        "year": 2016,
                        "rating": 7.9,
                        "download_count": 1200,
                        "genres": ["Drama", "Sci-Fi"],
                        "synopsis": "A linguist studies an alien arrival.",
                        "medium_cover_image": "https://img/medium.jpg",
                        "large_cover_image": "https://img/large.jpg",
                        "language": "en",
                        "torrents": [
                            {
                                "quality": "1080p",
                                "type": "bluray",
                                "size": "2.1 GB",
                                "url": "magnet:?xt=urn:btih:abc",
                                "hash": "abc",
                                "seeds": 50,
                                "peers": 5,
                            }
                        ],
                    }
                ]
            },
        }
        response.raise_for_status.return_value = None
        get = Mock(return_value=response)
        monkeypatch.setattr(YTS_provider.requests, "get", get)

        results = YTS_provider.YTSProvider().search("Arrival")

        assert len(results) == 1
        assert results[0] == {
            "id": 101,
            "title": "Arrival",
            "year": 2016,
            "rating": 7.9,
            "download_count": 1200,
            "genres": ["Drama", "Sci-Fi"],
            "synopsis": "A linguist studies an alien arrival.",
            "thumbnail": "https://img/medium.jpg",
            "large_cover": "https://img/large.jpg",
            "language": "en",
            "content_type": YTS_provider.YTS_CONTENT,
            "provider": YTS_provider.NAME,
            "torrents": [
                {
                    "quality": "1080p",
                    "type": "bluray",
                    "size": "2.1 GB",
                    "url": "magnet:?xt=urn:btih:abc",
                    "hash": "abc",
                    "seeds": 50,
                    "peers": 5,
                }
            ],
        }
        get.assert_called_once_with(
            YTS_provider.LIST_URLS,
            params={
                "limit": YTS_provider.RESULTS_PER_PROVIDER,
                "sort_by": "rating",
                "order_by": "desc",
                "query_term": "Arrival",
            },
            timeout=YTS_provider.DEFAULT_TIMEOUT,
            headers={"User-Agent": "pytest-agent"},
        )

    def test_request_error_returns_empty_results(self, monkeypatch):
        get = Mock(side_effect=requests.Timeout("provider timeout"))
        monkeypatch.setattr(YTS_provider.requests, "get", get)

        assert YTS_provider.YTSProvider().search("Arrival") == []


class TestEZTVProvider:

    def test_search_filters_formatted_shows_case_insensitively(self, monkeypatch):
        response = Mock()
        response.json.return_value = {
            "torrents": [
                {
                    "id": 1,
                    "title": "Dark S01E01",
                    "size_bytes": 1000,
                    "magnet_url": "magnet:?xt=urn:btih:dark",
                    "hash": "dark",
                    "seeds": 20,
                    "peers": 4,
                },
                {
                    "id": 2,
                    "title": "Severance S01E01",
                    "size_bytes": 2000,
                    "magnet_url": "magnet:?xt=urn:btih:severance",
                    "hash": "severance",
                    "seeds": 30,
                    "peers": 6,
                },
            ]
        }
        response.raise_for_status.return_value = None
        get = Mock(return_value=response)
        monkeypatch.setattr(EZTV_provider.requests, "get", get)

        results = EZTV_provider.EZTVProvider().search("DARK")

        assert len(results) == 1
        assert results[0]["title"] == "Dark S01E01"
        assert results[0]["content_type"] == EZTV_provider.EZTV_CONTENT
        assert results[0]["rating"] == 2.0
        assert results[0]["torrents"][0] == {
            "quality": "TV",
            "type": "tv",
            "size": 1000,
            "url": "magnet:?xt=urn:btih:dark",
            "hash": "dark",
            "seeds": 20,
            "peers": 4,
        }
        get.assert_called_once_with(
            EZTV_provider.GET_TORRENTS_URL,
            params={"limit": EZTV_provider.MAX_RESULTS, "page": 0},
            timeout=EZTV_provider.TIMEOUT,
        )

    def test_request_error_returns_empty_results(self, monkeypatch):
        get = Mock(side_effect=requests.Timeout("provider timeout"))
        monkeypatch.setattr(EZTV_provider.requests, "get", get)

        assert EZTV_provider.EZTVProvider().get_popular() == []


class TestTMDbProvider:

    def test_search_video_formats_first_result(self, monkeypatch):
        monkeypatch.setattr(TMDbProvider, "API_KEY", "test-api-key")
        response = Mock()
        response.json.return_value = {
            "results": [
                {
                    "id": 77,
                    "release_date": "2016-11-11",
                    "vote_average": 7.8,
                    "vote_count": 400,
                    "popularity": 12.5,
                    "overview": "A metadata summary.",
                    "poster_path": "/poster.jpg",
                    "backdrop_path": "/backdrop.jpg",
                },
                {"id": 88},
            ]
        }
        response.raise_for_status.return_value = None
        get = Mock(return_value=response)
        monkeypatch.setattr(TMDb_provider.requests, "get", get)

        result = TMDbProvider.search_video("Arrival", year=2016)

        assert result == {
            "tmdb_id": 77,
            "year": 2016,
            "rating": 7.8,
            "vote_count": 400,
            "popularity": 12.5,
            "overview": "A metadata summary.",
            "poster_path": f"{TMDb_provider.POSTER_URL}/poster.jpg",
            "backdrop_path": f"{TMDb_provider.BACKDROP_URL}/backdrop.jpg",
        }
        get.assert_called_once_with(
            TMDb_provider.MOVIE_URL,
            params={
                "api_key": "test-api-key",
                "query": "Arrival",
                "language": TMDb_provider.LANGUAGE,
                "year": 2016,
            },
            timeout=TMDb_provider.DEFAULT_TIMEOUT,
        )

    def test_missing_api_key_skips_network_request(self, monkeypatch):
        monkeypatch.setattr(TMDbProvider, "API_KEY", "")
        get = Mock()
        monkeypatch.setattr(TMDb_provider.requests, "get", get)

        assert TMDbProvider.search_tv("Severance") is None
        get.assert_not_called()

    def test_request_error_returns_no_metadata(self, monkeypatch):
        monkeypatch.setattr(TMDbProvider, "API_KEY", "test-api-key")
        get = Mock(side_effect=requests.Timeout("metadata timeout"))
        monkeypatch.setattr(TMDb_provider.requests, "get", get)

        assert TMDbProvider.search_tv("Severance") is None

    def test_enrichment_merges_metadata_without_losing_provider_data(
        self, monkeypatch
    ):
        metadata = {
            "tmdb_id": 77,
            "year": 2016,
            "rating": 7.8,
            "vote_count": 400,
            "popularity": 12.5,
            "overview": "TMDb summary",
            "poster_path": "https://img/poster.jpg",
            "backdrop_path": "https://img/backdrop.jpg",
        }
        search_video = Mock(return_value=metadata)
        monkeypatch.setattr(TMDbProvider, "search_video", search_video)
        result = {
            "provider": "YTS",
            "title": "Arrival",
            "year": 2015,
            "rating": 6.0,
            "synopsis": None,
            "thumbnail": None,
            "large_cover": None,
            "torrents": [{"hash": "abc"}],
        }

        index, enriched = TMDb_provider._enrich_one((3, result))

        assert index == 3
        assert enriched["tmdb_id"] == 77
        assert enriched["year"] == 2016
        assert enriched["rating"] == 7.8
        assert enriched["synopsis"] == "TMDb summary"
        assert enriched["thumbnail"] == "https://img/poster.jpg"
        assert enriched["large_cover"] == "https://img/backdrop.jpg"
        assert enriched["torrents"] == [{"hash": "abc"}]
        assert enriched["rating_source"] == TMDb_provider.NAME
        search_video.assert_called_once_with("Arrival", 2015)

    def test_extract_tv_title_removes_episode_and_release_tokens(self):
        assert TMDb_provider.extract_tv_title(
            "The.Office.US.S06E02.1080p.WEB-DL.x264-EZTV"
        ) == "The Office US"


class _StubProvider(base.Provider):

    def __init__(self, results=None, error=None):
        self.results = results or []
        self.error = error

    def search(self, query):
        if self.error:
            raise self.error
        return self.results

    def get_popular(self):
        return self.results


class TestProviderRegistry:

    def test_search_aggregates_deduplicates_sorts_and_paginates(
        self, monkeypatch
    ):
        first = _StubProvider(
            [
                {"title": "Arrival", "rating": 7.8},
                {"title": "Dune", "rating": 8.0},
            ]
        )
        second = _StubProvider(
            [
                {"title": "arrival", "rating": 9.0},
                {"title": "Interstellar", "rating": 8.5},
            ]
        )
        enrich = Mock(side_effect=lambda results: results)
        monkeypatch.setattr(
            "app.services.search.registry.enrich_with_tmdb",
            enrich,
        )

        result = ProviderRegistry([first, second]).search_all(
            "space",
            page=2,
            limit=2,
        )

        assert result == {
            "results": [
                {"title": "Arrival", "rating": 7.8},
            ],
            "page": 2,
            "limit": 2,
            "total_results": 3,
            "total_pages": 2,
        }
        enrich.assert_called_once()

    def test_provider_failure_does_not_discard_other_results(
        self, monkeypatch
    ):
        failing = _StubProvider(error=RuntimeError("provider unavailable"))
        working = _StubProvider([{"title": "Arrival", "rating": 7.8}])
        monkeypatch.setattr(
            "app.services.search.registry.enrich_with_tmdb",
            lambda results: results,
        )

        result = ProviderRegistry([failing, working]).search_all("Arrival")

        assert result["total_results"] == 1
        assert result["results"] == [{"title": "Arrival", "rating": 7.8}]
