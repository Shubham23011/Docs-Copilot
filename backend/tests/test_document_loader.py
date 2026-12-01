
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services.document_loader import (
    MAX_DOCUMENT_SIZE,
    LoadedDocument,
    load_document,
    validate_public_host,
    validate_url_scheme,
)


# --------------------------------------------------
# URL VALIDATION
# --------------------------------------------------

def test_validate_url_scheme_accepts_http():
    with patch(
        "app.services.document_loader.validate_public_host"
    ) as mock_validate:
        validate_url_scheme("http://example.com/docs")

    mock_validate.assert_called_once_with("example.com")


def test_validate_url_scheme_accepts_https():
    with patch(
        "app.services.document_loader.validate_public_host"
    ) as mock_validate:
        validate_url_scheme("https://example.com/docs")

    mock_validate.assert_called_once_with("example.com")


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/docs",
        "file:///etc/passwd",
        "javascript:alert(1)",
    ],
)
def test_validate_url_scheme_rejects_invalid_schemes(url):
    with pytest.raises(
        ValueError,
        match="Only HTTP and HTTPS URLs are allowed",
    ):
        validate_url_scheme(url)


def test_validate_url_scheme_rejects_missing_hostname():
    with pytest.raises(
        ValueError,
        match="hostname is required",
    ):
        validate_url_scheme("https:///docs")


# --------------------------------------------------
# SSRF / PUBLIC HOST VALIDATION
# --------------------------------------------------

@pytest.mark.parametrize(
    "hostname",
    [
        "127.0.0.1",
        "10.0.0.1",
        "192.168.1.1",
        "172.16.0.1",
        "::1",
    ],
)
def test_validate_public_host_rejects_non_public_ip(hostname):
    with pytest.raises(
        ValueError,
        match="non-public IP addresses",
    ):
        validate_public_host(hostname)


def test_validate_public_host_accepts_public_ip():
    validate_public_host("8.8.8.8")


def test_validate_public_host_rejects_private_dns_resolution():
    with patch(
        "app.services.document_loader.socket.getaddrinfo",
        return_value=[
            (None, None, None, None, ("192.168.1.10", 0))
        ],
    ):
        with pytest.raises(
            ValueError,
            match="non-public IP addresses",
        ):
            validate_public_host("internal.example.com")


def test_validate_public_host_rejects_dns_resolution_failure():
    import socket

    with patch(
        "app.services.document_loader.socket.getaddrinfo",
        side_effect=socket.gaierror("DNS lookup failed"),
    ):
        with pytest.raises(
            ValueError,
            match="Unable to resolve the source hostname",
        ):
            validate_public_host("invalid.example.com")


# --------------------------------------------------
# HELPERS FOR HTTP MOCKING
# --------------------------------------------------

class MockStreamResponse:
    def __init__(
        self,
        content,
        status_code=200,
        headers=None,
        url="https://example.com/docs",
    ):
        self.status_code = status_code
        self.headers = headers or {
            "content-type": "text/html"
        }
        self.url = httpx.URL(url)
        self.request = httpx.Request("GET", self.url)
        self.content = content

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "HTTP error",
                request=self.request,
                response=httpx.Response(
                    self.status_code,
                    request=self.request,
                ),
            )

    async def aiter_bytes(self):
        yield self.content


class MockAsyncClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.stream_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    def stream(self, method, url):
        self.stream_calls.append((method, str(url)))
        return next(self.responses)


def mock_client_factory(responses):
    client = MockAsyncClient(responses)

    return client, lambda **kwargs: client


# --------------------------------------------------
# SUCCESSFUL DOCUMENT LOADING
# --------------------------------------------------

@pytest.mark.anyio
async def test_load_document_extracts_html_content():
    html = b"""
    <html>
        <head>
            <title>FastAPI Documentation</title>
        </head>
        <body>
            <nav>Navigation content</nav>
            <main>
                <h1>Request Body</h1>
                <p>FastAPI uses Pydantic models to validate request data.</p>
            </main>
            <footer>Footer content</footer>
        </body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "text/html"},
    )

    client, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        result = await load_document(
            "https://example.com/docs"
        )

    assert isinstance(result, LoadedDocument)
    assert result.title == "FastAPI Documentation"
    assert "Request Body" in result.content
    assert "Pydantic models" in result.content
    assert "Navigation content" not in result.content
    assert "Footer content" not in result.content
    assert result.source_url == "https://example.com/docs"


@pytest.mark.anyio
async def test_load_document_uses_article_when_main_is_missing():
    html = b"""
    <html>
        <head><title>Article</title></head>
        <body>
            <article>
                <h1>Documentation Article</h1>
                <p>Article content is available here.</p>
            </article>
        </body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        result = await load_document(
            "https://example.com/article"
        )

    assert result.title == "Article"
    assert "Documentation Article" in result.content
    assert "Article content" in result.content


@pytest.mark.anyio
async def test_load_document_uses_untitled_document_when_title_missing():
    html = b"""
    <html>
        <body>
            <main>
                <p>Documentation without a title.</p>
            </main>
        </body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        result = await load_document(
            "https://example.com/docs"
        )

    assert result.title == "Untitled Document"


# --------------------------------------------------
# HTML CLEANUP AND CODE PRESERVATION
# --------------------------------------------------

@pytest.mark.anyio
async def test_load_document_removes_unwanted_html_elements():
    html = b"""
    <html>
        <head><title>Cleanup Test</title></head>
        <body>
            <main>
                <script>alert('test')</script>
                <style>.hidden { display: none; }</style>
                <h1>Documentation</h1>
                <p>Useful documentation content.</p>
                <form><input value="hidden"></form>
                <aside>Sidebar content</aside>
                <noscript>Fallback content</noscript>
                <svg><text>SVG content</text></svg>
            </main>
        </body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        result = await load_document(
            "https://example.com/docs"
        )

    assert "Useful documentation content." in result.content

    for unwanted in [
        "alert",
        "display: none",
        "hidden",
        "Sidebar content",
        "Fallback content",
        "SVG content",
    ]:
        assert unwanted not in result.content


@pytest.mark.anyio
async def test_load_document_preserves_code_blocks():
    html = b"""
    <html>
        <head><title>Code Example</title></head>
        <body>
            <main>
                <h1>Example</h1>
                <pre>def greet():
    print("Hello")
</pre>
            </main>
        </body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        result = await load_document(
            "https://example.com/docs"
        )

    assert "```text" in result.content
    assert 'print("Hello")' in result.content
    assert "```" in result.content


@pytest.mark.anyio
async def test_load_document_preserves_line_breaks():
    html = b"""
    <html>
        <head><title>Line Breaks</title></head>
        <body>
            <main>
                <p>First line<br>Second line</p>
            </main>
        </body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        result = await load_document(
            "https://example.com/docs"
        )

    assert "First line\nSecond line" in result.content


# --------------------------------------------------
# CONTENT TYPE VALIDATION
# --------------------------------------------------

@pytest.mark.anyio
async def test_load_document_rejects_non_html_content_type():
    response = MockStreamResponse(
        content=b'{"message": "not html"}',
        headers={"content-type": "application/json"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="does not return an HTML document",
        ):
            await load_document(
                "https://example.com/api"
            )


@pytest.mark.anyio
async def test_load_document_accepts_xhtml_content_type():
    html = b"""
    <html>
        <head><title>XHTML</title></head>
        <body><main><p>XHTML documentation.</p></main></body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "application/xhtml+xml"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        result = await load_document(
            "https://example.com/docs"
        )

    assert result.title == "XHTML"
    assert "XHTML documentation" in result.content


# --------------------------------------------------
# SIZE LIMIT VALIDATION
# --------------------------------------------------

@pytest.mark.anyio
async def test_load_document_rejects_content_length_over_limit():
    response = MockStreamResponse(
        content=b"small",
        headers={
            "content-type": "text/html",
            "content-length": str(MAX_DOCUMENT_SIZE + 1),
        },
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="5 MB size limit",
        ):
            await load_document(
                "https://example.com/large"
            )


@pytest.mark.anyio
async def test_load_document_rejects_streamed_content_over_limit():
    response = MockStreamResponse(
        content=b"x" * (MAX_DOCUMENT_SIZE + 1),
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="5 MB size limit",
        ):
            await load_document(
                "https://example.com/large"
            )


@pytest.mark.anyio
async def test_load_document_rejects_invalid_content_length():
    response = MockStreamResponse(
        content=b"small",
        headers={
            "content-type": "text/html",
            "content-length": "invalid",
        },
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="Invalid Content-Length",
        ):
            await load_document(
                "https://example.com/docs"
            )


@pytest.mark.anyio
async def test_load_document_rejects_negative_content_length():
    response = MockStreamResponse(
        content=b"small",
        headers={
            "content-type": "text/html",
            "content-length": "-1",
        },
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="Invalid Content-Length",
        ):
            await load_document(
                "https://example.com/docs"
            )


# --------------------------------------------------
# HTTP AND REDIRECT HANDLING
# --------------------------------------------------

@pytest.mark.anyio
async def test_load_document_follows_valid_redirect():
    html = b"""
    <html>
        <head><title>Redirected Page</title></head>
        <body><main><p>Redirect destination content.</p></main></body>
    </html>
    """

    redirect_response = MockStreamResponse(
        content=b"",
        status_code=302,
        headers={"location": "https://example.com/final"},
        url="https://example.com/docs",
    )

    final_response = MockStreamResponse(
        content=html,
        status_code=200,
        headers={"content-type": "text/html"},
        url="https://example.com/final",
    )

    client, factory = mock_client_factory(
        [redirect_response, final_response]
    )

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ) as mock_validate,
    ):
        result = await load_document(
            "https://example.com/docs"
        )

    assert result.title == "Redirected Page"
    assert "Redirect destination content." in result.content

    assert len(client.stream_calls) == 2
    assert client.stream_calls[1][1] == "https://example.com/final"

    assert mock_validate.call_count == 3


@pytest.mark.anyio
async def test_load_document_rejects_redirect_without_location():
    response = MockStreamResponse(
        content=b"",
        status_code=302,
        headers={},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="does not contain a location",
        ):
            await load_document(
                "https://example.com/docs"
            )


@pytest.mark.anyio
async def test_load_document_rejects_redirect_to_private_host():
    redirect_response = MockStreamResponse(
        content=b"",
        status_code=302,
        headers={"location": "http://127.0.0.1/admin"},
    )

    _, factory = mock_client_factory([redirect_response])

    def validate_url(url):
        if "127.0.0.1" in url:
            raise ValueError("URLs resolving to non-public IP addresses are not allowed.")

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
            side_effect=validate_url,
        ),
    ):
        with pytest.raises(
            ValueError,
            match="non-public IP addresses",
        ):
            await load_document(
                "https://example.com/docs"
            )


@pytest.mark.anyio
async def test_load_document_rejects_too_many_redirects():
    redirects = [
        MockStreamResponse(
            content=b"",
            status_code=302,
            headers={"location": f"https://example.com/page-{index}"},
        )
        for index in range(6)
    ]

    _, factory = mock_client_factory(redirects)

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="Maximum number of redirects exceeded",
        ):
            await load_document(
                "https://example.com/docs"
            )


@pytest.mark.anyio
async def test_load_document_propagates_http_status_error():
    response = MockStreamResponse(
        content=b"Not found",
        status_code=404,
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(httpx.HTTPStatusError):
            await load_document(
                "https://example.com/missing"
            )


# --------------------------------------------------
# EMPTY CONTENT
# --------------------------------------------------

@pytest.mark.anyio
async def test_load_document_rejects_empty_extracted_content():
    html = b"""
    <html>
        <head><title>Empty Page</title></head>
        <body>
            <main>
                <script>alert("test")</script>
                <style>.hidden { display: none; }</style>
            </main>
        </body>
    </html>
    """

    response = MockStreamResponse(
        content=html,
        headers={"content-type": "text/html"},
    )

    _, factory = mock_client_factory([response])

    with (
        patch(
            "app.services.document_loader.httpx.AsyncClient",
            side_effect=factory,
        ),
        patch(
            "app.services.document_loader.validate_url_scheme",
        ),
    ):
        with pytest.raises(
            ValueError,
            match="No readable text",
        ):
            await load_document(
                "https://example.com/empty"
            )
