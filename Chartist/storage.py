from whitenoise.storage import CompressedManifestStaticFilesStorage


class StaticStorage(CompressedManifestStaticFilesStorage):  # type: ignore[misc]
    """
    Rewrites file names inside CSS only. In JavaScript only source map
    comments would be rewritten, and the chart libraries refer to source maps
    that are not included, which would stop `collectstatic`.
    """

    patterns = tuple(
        pattern
        for pattern in CompressedManifestStaticFilesStorage.patterns
        if pattern[0] == "*.css"
    )
