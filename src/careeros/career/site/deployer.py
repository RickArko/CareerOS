"""Deploy rendered job sites to S3 or a local directory."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from careeros.config import load as load_careeros_config

_CONTENT_TYPES: dict[str, str] = {
    ".html": "text/html",
    ".pdf": "application/pdf",
    ".css": "text/css",
    ".js": "application/javascript",
}


def deploy_to_s3(
    site_dir: Path,
    token: str,
    bucket: str,
    expires_days: int = 7,
) -> str:
    """Upload site files to S3 and return a pre-signed URL.

    Parameters
    ----------
    site_dir:
        Local directory containing the rendered site (index.html, etc.).
    token:
        Unique deployment token used as the S3 key prefix.
    bucket:
        Target S3 bucket name.
    expires_days:
        Number of days the pre-signed URL remains valid.

    Returns
    -------
    str
        A pre-signed URL for the uploaded ``index.html``.

    Raises
    ------
    ImportError
        If *boto3* is not installed.
    """
    try:
        import boto3
    except ImportError:
        raise ImportError(
            "boto3 is required for S3 deployment. "
            "Install with: uv pip install 'careeros[site]'"
        ) from None

    s3 = boto3.client("s3")
    prefix = f"j/{token}"
    expires_seconds = expires_days * 86400

    # Upload and pre-sign resume.pdf first so we can inject the URL
    # into the HTML.  The bucket is private, so relative links return
    # 403 — every downloadable asset needs its own pre-signed URL.
    resume_path = site_dir / "resume.pdf"
    resume_presigned: str | None = None
    if resume_path.exists():
        resume_key = f"{prefix}/resume.pdf"
        s3.upload_file(
            str(resume_path),
            bucket,
            resume_key,
            ExtraArgs={"ContentType": "application/pdf"},
        )
        resume_presigned = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": resume_key},
            ExpiresIn=expires_seconds,
        )

    # Read index.html and rewrite resume links to use pre-signed URL
    index_path = site_dir / "index.html"
    html = index_path.read_text(encoding="utf-8")
    if resume_presigned:
        html = html.replace('href="resume.pdf"', f'href="{resume_presigned}"')

    # Upload the patched HTML
    s3.put_object(
        Bucket=bucket,
        Key=f"{prefix}/index.html",
        Body=html.encode("utf-8"),
        ContentType="text/html",
    )

    # Generate pre-signed URL for the page itself
    url: str = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": f"{prefix}/index.html"},
        ExpiresIn=expires_seconds,
    )
    return url


def remove_from_s3(token: str, bucket: str) -> None:
    """Delete all objects at prefix ``j/{token}/``.

    Silently returns if *boto3* is not installed.
    """
    try:
        import boto3
    except ImportError:
        return  # No boto3, nothing to remove

    s3 = boto3.client("s3")
    prefix = f"j/{token}/"
    response = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
    if "Contents" in response:
        objects = [{"Key": obj["Key"]} for obj in response["Contents"]]
        s3.delete_objects(Bucket=bucket, Delete={"Objects": objects})


def deploy_public_prefix(
    site_dir: Path,
    bucket: str,
    prefix: str,
    *,
    cache_seconds: int = 300,
) -> dict[str, str]:
    """Upload ``site/index.html`` and ``site/resume.pdf`` to ``s3://{bucket}/{prefix}/``.

    Unlike :func:`deploy_to_s3`, this does not rewrite ``href="resume.pdf"`` (the
    relative link resolves naturally when both objects sit under the same prefix)
    and does not generate pre-signed URLs. The caller is expected to front this
    prefix with a public CloudFront alias (e.g. ``{prefix}.{site.domain}``).

    Returns a dict mapping filename → ``s3://`` URI for each uploaded object.
    """

    try:
        import boto3
    except ImportError:
        raise ImportError(
            "boto3 is required for S3 deployment. "
            "Install with: uv pip install 'careeros[site]'"
        ) from None

    s3 = boto3.client("s3")
    uploaded: dict[str, str] = {}
    cache_control = f"max-age={cache_seconds}"

    index_path = site_dir / "index.html"
    if not index_path.exists():
        raise FileNotFoundError(f"no index.html under {site_dir}")
    s3.upload_file(
        str(index_path),
        bucket,
        f"{prefix}/index.html",
        ExtraArgs={"ContentType": "text/html", "CacheControl": cache_control},
    )
    uploaded["index.html"] = f"s3://{bucket}/{prefix}/index.html"

    resume_path = site_dir / "resume.pdf"
    if resume_path.exists():
        download_filename = load_careeros_config().owner.effective_resume_filename
        s3.upload_file(
            str(resume_path),
            bucket,
            f"{prefix}/resume.pdf",
            ExtraArgs={
                "ContentType": "application/pdf",
                "CacheControl": cache_control,
                "ContentDisposition": f'attachment; filename="{download_filename}"',
            },
        )
        uploaded["resume.pdf"] = f"s3://{bucket}/{prefix}/resume.pdf"

    return uploaded


def remove_public_prefix(bucket: str, prefix: str) -> int:
    """Delete every object under ``s3://{bucket}/{prefix}/`` and return the count."""

    try:
        import boto3
    except ImportError:
        return 0

    s3 = boto3.client("s3")
    response = s3.list_objects_v2(Bucket=bucket, Prefix=f"{prefix}/")
    contents = response.get("Contents", [])
    if not contents:
        return 0
    objects = [{"Key": obj["Key"]} for obj in contents]
    s3.delete_objects(Bucket=bucket, Delete={"Objects": objects})
    return len(objects)


def verify_public_upload(
    site_dir: Path,
    bucket: str,
    prefix: str,
) -> dict[str, bool]:
    """Compare each local file's md5 against the S3 object's ETag.

    S3 ETags for simple (non-multipart) uploads are the md5 of the object body,
    which lets us confirm the uploaded bytes match the local file byte-for-byte
    without a full re-download.
    """

    try:
        import boto3
    except ImportError:
        return {}

    s3 = boto3.client("s3")
    results: dict[str, bool] = {}
    for filename in ("index.html", "resume.pdf"):
        local = site_dir / filename
        if not local.exists():
            continue
        local_md5 = hashlib.md5(local.read_bytes()).hexdigest()
        try:
            response = s3.head_object(Bucket=bucket, Key=f"{prefix}/{filename}")
        except Exception:
            results[filename] = False
            continue
        etag = str(response.get("ETag", "")).strip('"')
        results[filename] = etag == local_md5
    return results


def deploy_local(
    site_dir: Path,
    token: str,
    serve_dir: Path,
) -> str:
    """Copy site to a local serve directory.

    This is the fallback deployment target when S3 is not available.

    Parameters
    ----------
    site_dir:
        Source directory containing the rendered site files.
    token:
        Unique deployment token (used as subdirectory name).
    serve_dir:
        Root directory where sites are served from.

    Returns
    -------
    str
        A ``file://`` URI pointing to the deployed ``index.html``.
    """
    dest = serve_dir / "j" / token
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(site_dir, dest, dirs_exist_ok=True)
    index = dest / "index.html"
    return index.as_uri()
