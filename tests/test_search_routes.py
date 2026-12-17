import pytest

from app.core.configs import PROVIDERS_CONFIG

pytestmark = [
    pytest.mark.search,
    pytest.mark.api,
    pytest.mark.integration,
    pytest.mark.usefixtures("mock_search_route_service"),
]


class TestSearchRoutesAuth:

    def test_search_without_auth(self, client):
        response = client.get("/api/search/", query_string={"query": "test"})

        assert response.status_code == 401

    def test_search_invalid_token(self, client, invalid_auth_headers):
        response = client.get(
            "/api/search/",
            query_string={"query": "test"},
            headers=invalid_auth_headers,
        )

        assert response.status_code == 401

    def test_search_valid_token(self, client, auth_headers, mock_search_route_service):
        response = client.get(
            "/api/search/",
            query_string={"query": "test", "page": 2, "limit": 5},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.get_json() == {
            "movies": {"results": [], "total_results": 0, "total_pages": 0},
            "tv_shows": {"results": [], "total_results": 0, "total_pages": 0},
            "page": 2,
            "limit": 5,
            "query": "test",
        }
        mock_search_route_service.unified_search.assert_called_once_with("test", 2, 5)


class TestSearchRoutesQueries:

    @pytest.mark.parametrize("query", [
        "Breaking Bad", "Game of Thrones", "Inception", "The Matrix",
    ])
    def test_search_forwards_query(
        self, client, auth_headers, mock_search_route_service, query
    ):
        response = client.get(
            "/api/search/",
            query_string={"query": query},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.get_json()["query"] == query
        mock_search_route_service.unified_search.assert_called_once_with(
            query,
            1,
            PROVIDERS_CONFIG["pagination"]["max_per_page"],
        )

    def test_empty_query_returns_popular_results(
        self, client, auth_headers, mock_search_route_service
    ):
        response = client.get("/api/search/", headers=auth_headers)

        assert response.status_code == 200
        assert response.get_json()["movies"]["results"] == []
        assert response.get_json()["tv_shows"]["results"] == []
        mock_search_route_service.unified_search.assert_called_once_with(
            "",
            1,
            PROVIDERS_CONFIG["pagination"]["max_per_page"],
        )

    @pytest.mark.parametrize("query", ["C++", "Amélie", "'; DROP TABLE videos; --"])
    def test_search_preserves_query_text(
        self, client, auth_headers, mock_search_route_service, query
    ):
        response = client.get(
            "/api/search/",
            query_string={"query": query},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.get_json()["query"] == query
        mock_search_route_service.unified_search.assert_called_once_with(
            query,
            1,
            PROVIDERS_CONFIG["pagination"]["max_per_page"],
        )

    def test_query_shorter_than_two_characters_is_rejected(
        self, client, auth_headers, mock_search_route_service
    ):
        response = client.get(
            "/api/search/",
            query_string={"query": "a"},
            headers=auth_headers,
        )

        assert response.status_code == 400
        assert response.get_json()["status_code"] == 400
        mock_search_route_service.unified_search.assert_not_called()


class TestSearchRoutesPagination:

    @pytest.mark.parametrize("page,limit", [
        (1, 10), (2, 20), (1, 50),
    ])
    def test_valid_pagination_is_forwarded(
        self, client, auth_headers, mock_search_route_service, page, limit
    ):
        response = client.get(
            "/api/search/",
            query_string={"query": "test", "page": page, "limit": limit},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.get_json()["page"] == page
        assert response.get_json()["limit"] == limit
        mock_search_route_service.unified_search.assert_called_once_with(
            "test", page, limit
        )

    @pytest.mark.parametrize("page,limit", [
        (0, 10), (1, 0), (-1, 10), (1, -10),
    ])
    def test_invalid_pagination_returns_validation_error(
        self, client, auth_headers, mock_search_route_service, page, limit
    ):
        response = client.get(
            "/api/search/",
            query_string={"query": "test", "page": page, "limit": limit},
            headers=auth_headers,
        )

        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422
        mock_search_route_service.unified_search.assert_not_called()

    def test_missing_page_and_limit_use_schema_defaults(
        self, client, auth_headers, mock_search_route_service
    ):
        response = client.get(
            "/api/search/",
            query_string={"query": "test"},
            headers=auth_headers,
        )

        assert response.status_code == 200
        mock_search_route_service.unified_search.assert_called_once_with(
            "test",
            1,
            PROVIDERS_CONFIG["pagination"]["max_per_page"],
        )


class TestSearchRoutesValidation:

    def test_query_over_schema_limit_returns_validation_error(
        self, client, auth_headers, mock_search_route_service
    ):
        response = client.get(
            "/api/search/",
            query_string={"query": "x" * 101},
            headers=auth_headers,
        )

        assert response.status_code == 422
        assert response.get_json()["status_code"] == 422
        mock_search_route_service.unified_search.assert_not_called()
