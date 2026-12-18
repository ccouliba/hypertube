"""Search domain Marshmallow schemas"""
from marshmallow import Schema, fields, validate, EXCLUDE
from app.services.search import providers_settings
from app.services.video.models import DownloadStatus

_MAX_PER_PAGE: int = providers_settings["RESULTS_MAX_PER_PAGE"]
_MAX_TOTAL: int = providers_settings["RESULTS_TOTAL_RESULTS"]


class SearchQuerySchema(Schema):
    """Query parameters for the search endpoint"""

    class Meta:
        unknown = EXCLUDE

    query = fields.Str(
        load_default="",
        validate=validate.Length(
            min=0,
            max=100,
            error="Search query must be under 100 characters",
        ),
    )
    page = fields.Int(
        load_default=1,
        validate=validate.Range(min=1, error="Page must be >= 1"),
    )
    limit = fields.Int(
        load_default=_MAX_PER_PAGE,
        validate=validate.Range(
            min=1,
            max=_MAX_TOTAL,
            error=f"Limit must be between 1 and {_MAX_TOTAL}",
        ),
    )


class SearchTorrentSchema(Schema):
    quality = fields.Str(allow_none=True)
    type = fields.Str(allow_none=True)
    size = fields.Str(allow_none=True)
    url = fields.Str(allow_none=True)
    hash = fields.Str(allow_none=True)
    seeds = fields.Int(allow_none=True)
    peers = fields.Int(allow_none=True)


class SearchVideoSchema(Schema):
    id = fields.Int(allow_none=True)
    title = fields.Str(required=True)
    year = fields.Int(allow_none=True)
    rating = fields.Float(allow_none=True)
    download_count = fields.Int(allow_none=True)
    download_count = fields.Int(allow_none=True)
    genres = fields.List(fields.Str(), allow_none=True)
    synopsis = fields.Str(allow_none=True)
    thumbnail = fields.Str(allow_none=True)
    large_cover = fields.Str(allow_none=True)
    language = fields.Str(allow_none=True)
    content_type = fields.Str(required=True)
    torrents = fields.List(fields.Nested(SearchTorrentSchema), required=True)
    provider = fields.Str(allow_none=True)
    selected_torrent_hash = fields.Str(allow_none=True)
    downloaded = fields.Bool()
    download_status = fields.Str(
        allow_none=True,
        validate=validate.OneOf([status.value for status in DownloadStatus]),
    )
    download_progress = fields.Float()
    file_path = fields.Str(allow_none=True)


class PaginatedSearchSchema(Schema):
    results = fields.List(fields.Nested(SearchVideoSchema), required=True)
    total_results = fields.Int(required=True)
    total_pages = fields.Int(required=True)


class SearchResponseSchema(Schema):
    movies = fields.Nested(PaginatedSearchSchema, required=True)
    tv_shows = fields.Nested(PaginatedSearchSchema, required=True)
    page = fields.Int(required=True)
    limit = fields.Int(required=True)
    query = fields.Str(required=True)
