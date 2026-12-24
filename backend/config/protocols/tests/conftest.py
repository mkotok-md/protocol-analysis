from collections.abc import Callable, Iterator

import boto3
import pymupdf
import pytest
from moto import mock_aws


@pytest.fixture(autouse=True)
def s3() -> Iterator[None]:
    """An empty in-memory S3 for every test."""
    with mock_aws():
        yield


@pytest.fixture
def s3_keys() -> Callable[[], list[str]]:
    """List the keys in the protocols bucket."""

    def keys() -> list[str]:
        client = boto3.client("s3")
        if not client.list_buckets()["Buckets"]:
            return []
        objects = client.list_objects_v2(Bucket="protocols-test").get("Contents", [])
        return [item["Key"] for item in objects]

    return keys


@pytest.fixture
def make_pdf() -> Callable[..., bytes]:
    """Build a PDF with one page per text; an empty text makes a blank page."""

    def build(*texts: str, password: str = "") -> bytes:
        with pymupdf.open() as document:
            for text in texts:
                page = document.new_page()
                if text:
                    page.insert_text((72, 72), text)
            if password:
                data: bytes = document.tobytes(
                    encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw=password, user_pw=password
                )
            else:
                data = document.tobytes()
        return data

    return build
