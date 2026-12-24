"""Protocol PDFs in S3 (LocalStack locally). boto3 reads the AWS_* environment variables."""

from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

_CONFIG = Config(
    connect_timeout=3,
    read_timeout=30,
    retries={"total_max_attempts": 2},
    # LocalStack's host name has no per-bucket subdomains.
    s3={"addressing_style": "path"},
)


class StorageError(Exception):
    """S3 is unreachable or refused the request."""


def _client() -> S3Client:
    # A session per call: boto3's shared default session isn't thread-safe.
    return boto3.session.Session().client("s3", config=_CONFIG)


def _create_bucket(client: S3Client) -> None:
    region = client.meta.region_name
    try:
        if region == "us-east-1":  # S3 rejects this region as a LocationConstraint
            client.create_bucket(Bucket=settings.PROTOCOLS_S3_BUCKET)
        else:
            client.create_bucket(
                Bucket=settings.PROTOCOLS_S3_BUCKET,
                CreateBucketConfiguration={"LocationConstraint": region},  # type: ignore[typeddict-item]
            )
    except client.exceptions.BucketAlreadyOwnedByYou:
        pass  # another upload created it first


def put_pdf(key: str, data: bytes) -> None:
    """Store a PDF, creating the bucket on first use."""

    def put(client: S3Client) -> None:
        client.put_object(
            Bucket=settings.PROTOCOLS_S3_BUCKET,
            Key=key,
            Body=data,
            ContentType="application/pdf",
        )

    try:
        client = _client()
        try:
            put(client)
        except client.exceptions.NoSuchBucket:
            _create_bucket(client)
            put(client)
    except (BotoCoreError, ClientError) as exc:
        raise StorageError(str(exc)) from exc


def get_pdf(key: str) -> bytes:
    try:
        return _client().get_object(Bucket=settings.PROTOCOLS_S3_BUCKET, Key=key)["Body"].read()
    except (BotoCoreError, ClientError) as exc:
        raise StorageError(str(exc)) from exc


def delete_pdf(key: str) -> None:
    try:
        _client().delete_object(Bucket=settings.PROTOCOLS_S3_BUCKET, Key=key)
    except (BotoCoreError, ClientError) as exc:
        raise StorageError(str(exc)) from exc
