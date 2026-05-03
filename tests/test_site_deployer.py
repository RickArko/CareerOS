"""Tests for the site deployer module."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from careeros.career.site.deployer import deploy_local, deploy_to_s3, remove_from_s3


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _make_site(tmp_path: Path, *, include_resume: bool = False) -> Path:
    """Create a minimal site directory with an index.html."""
    site_dir = tmp_path / "site"
    site_dir.mkdir()
    (site_dir / "index.html").write_text("<html>hello</html>", encoding="utf-8")
    if include_resume:
        (site_dir / "resume.pdf").write_bytes(b"%PDF-1.4 fake")
    return site_dir


# ------------------------------------------------------------------
# deploy_local
# ------------------------------------------------------------------


def test_deploy_local_creates_files(tmp_path: Path) -> None:
    """deploy_local copies index.html and returns a file:// URL."""
    site_dir = _make_site(tmp_path)
    serve_dir = tmp_path / "serve"

    url = deploy_local(site_dir, "abc123", serve_dir)

    dest = serve_dir / "j" / "abc123" / "index.html"
    assert dest.exists()
    assert dest.read_text(encoding="utf-8") == "<html>hello</html>"
    assert url.startswith("file://")
    assert url.endswith("index.html")


def test_deploy_local_with_resume(tmp_path: Path) -> None:
    """deploy_local copies resume.pdf when present in source."""
    site_dir = _make_site(tmp_path, include_resume=True)
    serve_dir = tmp_path / "serve"

    deploy_local(site_dir, "tok42", serve_dir)

    resume_dest = serve_dir / "j" / "tok42" / "resume.pdf"
    assert resume_dest.exists()
    assert resume_dest.read_bytes() == b"%PDF-1.4 fake"


# ------------------------------------------------------------------
# deploy_to_s3 (mocked)
# ------------------------------------------------------------------


def test_deploy_to_s3_calls_boto3(tmp_path: Path) -> None:
    """deploy_to_s3 uploads index.html via put_object and returns a pre-signed URL."""
    site_dir = _make_site(tmp_path)
    mock_client = MagicMock()
    mock_client.generate_presigned_url.return_value = (
        "https://bucket.s3.amazonaws.com/j/tok/index.html?sig=abc"
    )

    with patch.dict("sys.modules", {"boto3": MagicMock()}):
        import sys

        sys.modules["boto3"].client.return_value = mock_client

        url = deploy_to_s3(site_dir, "tok", "my-bucket", expires_days=3)

    # index.html is uploaded via put_object so the HTML can be patched
    # to inject pre-signed URLs before upload.
    mock_client.put_object.assert_called_once_with(
        Bucket="my-bucket",
        Key="j/tok/index.html",
        Body=b"<html>hello</html>",
        ContentType="text/html",
    )

    # No resume in this fixture, so upload_file should not be called.
    mock_client.upload_file.assert_not_called()

    # Verify pre-signed URL was generated for the index
    mock_client.generate_presigned_url.assert_called_once_with(
        "get_object",
        Params={"Bucket": "my-bucket", "Key": "j/tok/index.html"},
        ExpiresIn=3 * 86400,
    )
    assert url == "https://bucket.s3.amazonaws.com/j/tok/index.html?sig=abc"


def test_deploy_to_s3_uploads_resume(tmp_path: Path) -> None:
    """deploy_to_s3 uploads resume.pdf via upload_file and index.html via put_object."""
    site_dir = _make_site(tmp_path, include_resume=True)
    mock_client = MagicMock()
    mock_client.generate_presigned_url.return_value = "https://example.com"

    with patch.dict("sys.modules", {"boto3": MagicMock()}):
        import sys

        sys.modules["boto3"].client.return_value = mock_client

        deploy_to_s3(site_dir, "tok", "my-bucket")

    # resume.pdf is uploaded via upload_file
    mock_client.upload_file.assert_called_once_with(
        str(site_dir / "resume.pdf"),
        "my-bucket",
        "j/tok/resume.pdf",
        ExtraArgs={"ContentType": "application/pdf"},
    )

    # index.html is uploaded via put_object (so HTML can be patched first)
    mock_client.put_object.assert_called_once()
    put_kwargs = mock_client.put_object.call_args.kwargs
    assert put_kwargs["Bucket"] == "my-bucket"
    assert put_kwargs["Key"] == "j/tok/index.html"
    assert put_kwargs["ContentType"] == "text/html"

    # Pre-signed URLs are generated for both resume and index
    assert mock_client.generate_presigned_url.call_count == 2


def test_deploy_to_s3_without_boto3(tmp_path: Path) -> None:
    """deploy_to_s3 raises ImportError with helpful message when boto3 missing."""
    site_dir = _make_site(tmp_path)

    with patch.dict("sys.modules", {"boto3": None}):
        with pytest.raises(ImportError, match="boto3 is required"):
            deploy_to_s3(site_dir, "tok", "my-bucket")


# ------------------------------------------------------------------
# remove_from_s3 (mocked)
# ------------------------------------------------------------------


def test_remove_from_s3_calls_delete() -> None:
    """remove_from_s3 lists and deletes objects under the token prefix."""
    mock_client = MagicMock()
    mock_client.list_objects_v2.return_value = {
        "Contents": [
            {"Key": "j/tok/index.html"},
            {"Key": "j/tok/resume.pdf"},
        ]
    }

    with patch.dict("sys.modules", {"boto3": MagicMock()}):
        import sys

        sys.modules["boto3"].client.return_value = mock_client

        remove_from_s3("tok", "my-bucket")

    mock_client.list_objects_v2.assert_called_once_with(
        Bucket="my-bucket", Prefix="j/tok/"
    )
    mock_client.delete_objects.assert_called_once_with(
        Bucket="my-bucket",
        Delete={
            "Objects": [
                {"Key": "j/tok/index.html"},
                {"Key": "j/tok/resume.pdf"},
            ]
        },
    )


def test_remove_from_s3_no_objects() -> None:
    """remove_from_s3 does not call delete when no objects found."""
    mock_client = MagicMock()
    mock_client.list_objects_v2.return_value = {}

    with patch.dict("sys.modules", {"boto3": MagicMock()}):
        import sys

        sys.modules["boto3"].client.return_value = mock_client

        remove_from_s3("tok", "my-bucket")

    mock_client.delete_objects.assert_not_called()


def test_remove_from_s3_without_boto3() -> None:
    """remove_from_s3 silently returns when boto3 is not installed."""
    with patch.dict("sys.modules", {"boto3": None}):
        # Should not raise
        remove_from_s3("tok", "my-bucket")
