import ipaddress, re
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

MAX_DOCUMENT_SIZE = 5 * 1024 * 1024  # 5 MB


@dataclass
class LoadedDocument:
    title: str
    content: str
    source_url: str

def validate_url_scheme(url: str) -> None:
    parsed_url = urlparse(url)

    if parsed_url.scheme not in ("http", "https"):
        raise ValueError(
            "Only HTTP and HTTPS URLs are allowed."
        )

    if not parsed_url.hostname:
        raise ValueError("Invalid URL: hostname is required.")

    validate_public_host(parsed_url.hostname)

def validate_public_host(hostname: str) -> None:
    try:
        ip_addresses = [
            ipaddress.ip_address(hostname)
        ]
    except ValueError:
        try:
            ip_addresses = list(
                {
                    ipaddress.ip_address(result[4][0])
                    for result in socket.getaddrinfo(
                        hostname,
                        None,
                        type=socket.SOCK_STREAM,
                    )
                }
            )
        except socket.gaierror as exc:
            raise ValueError(
                "Unable to resolve the source hostname."
            ) from exc

    if not ip_addresses:
        raise ValueError("Unable to resolve the source hostname.")

    for ip_address in ip_addresses:
        if not ip_address.is_global:
            raise ValueError(
                "URLs resolving to non-public IP addresses are not allowed."
            )


async def load_document(url: str) -> LoadedDocument:
    validate_url_scheme(url)
    timeout = httpx.Timeout(20.0)

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
        headers={
            "User-Agent": "DocsCopilot/1.0",
            "Accept-Encoding": "identity",
        },
    ) as client:

        current_url = url

        for redirect_count in range(6):
            # Validate every destination before requesting it.
            validate_url_scheme(current_url)

            async with client.stream("GET", current_url) as streamed_response:

                if streamed_response.status_code in (301, 302, 303, 307, 308):
                    location = streamed_response.headers.get("location")

                    if not location:
                        raise ValueError(
                            "Redirect response does not contain a location."
                        )

                    current_url = urljoin(
                        str(streamed_response.url),
                        location,
                    )
                    continue

                streamed_response.raise_for_status()

                content_length = streamed_response.headers.get("content-length")

                if content_length:
                    try:
                        declared_size = int(content_length)
                    except ValueError as exc:
                        raise ValueError("Invalid Content-Length header.") from exc

                    if declared_size < 0:
                        raise ValueError("Invalid Content-Length header.")

                    if declared_size > MAX_DOCUMENT_SIZE:
                        raise ValueError("Document exceeds the 5 MB size limit.")

                chunks = []
                total_size = 0

                async for chunk in streamed_response.aiter_bytes():
                    total_size += len(chunk)

                    if total_size > MAX_DOCUMENT_SIZE:
                        raise ValueError("Document exceeds the 5 MB size limit.")

                    chunks.append(chunk)

                response = httpx.Response(
                    status_code=streamed_response.status_code,
                    headers=streamed_response.headers,
                    content=b"".join(chunks),
                    request=streamed_response.request,
                )

                break

        else:
            raise ValueError(
                "Maximum number of redirects exceeded."
            )

    content_type = response.headers.get("content-type", "").lower()

    if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
        raise ValueError("The provided URL does not return an HTML document.")

    soup = BeautifulSoup(response.text, "lxml")

    title = (
        soup.title.get_text(strip=True)
        if soup.title
        else "Untitled Document"
    )

    # Remove elements that usually do not contain main documentation content.
    for element in soup([
        "script",
        "style",
        "nav",
        "footer",
        "header",
        "aside",
        "form",
        "noscript",
        "svg",
    ]):
        element.decompose()

    # Prefer the main documentation content when available.
    main_content = (
        soup.find("main")
        or soup.find("article")
        or soup.body
        or soup
    )

    # Temporarily extract code blocks to preserve their formatting.
    code_blocks = []

    for index, pre in enumerate(main_content.find_all("pre")):
        placeholder = f"__DOCS_COPILOT_CODE_BLOCK_{index}__"
        code = pre.get_text(separator="", strip=False).strip("\n")

        code_blocks.append((placeholder, code))
        pre.replace_with(placeholder)
    # Preserve meaningful HTML block boundaries while keeping inline
    # elements such as <strong>, <code>, and <span> together.
    for br in main_content.find_all("br"):
        br.replace_with("\n")

    block_tags = [
        "address", "article", "blockquote", "dd", "div",
        "dl", "dt", "figcaption", "figure",
        "h1", "h2", "h3", "h4", "h5", "h6",
        "li", "ol", "p", "pre", "section",
        "table", "tr", "ul",
    ]

    for element in main_content.find_all(block_tags):
        element.append("\n\n")

    content = main_content.get_text(separator="", strip=False)

    # Normalize whitespace within lines and remove empty lines.
    content = "\n".join(
        " ".join(line.split()) if line.strip() else ""
        for line in content.splitlines()
    )

    content = re.sub(r"\n{3,}", "\n\n", content).strip()

    # Restore code blocks with Markdown fences to preserve their boundaries.
    for placeholder, code in code_blocks:
        fenced_code = f"```text\n{code}\n```"
        content = content.replace(placeholder, fenced_code)

    if not content:
        raise ValueError("No readable text could be extracted from the webpage.")

    return LoadedDocument(
        title=title,
        content=content,
        source_url=str(response.url),
    )
