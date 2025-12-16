"""
S3 Utility Functions for Agentnomics Platform

Handles file uploads, downloads, and management for S3 bucket:
agentnomics-files-20251007-222827 (us-west-2)
"""

import os
import boto3
from pathlib import Path
from typing import Optional, Dict, Any, BinaryIO
import hashlib
from botocore.exceptions import ClientError, NoCredentialsError

# Local storage fallback
LOCAL_STORAGE_ROOT = Path(
    os.getenv(
        'LOCAL_STORAGE_ROOT',
        Path(__file__).resolve().parent / 'local_storage'
    )
)
LOCAL_STORAGE_ROOT.mkdir(parents=True, exist_ok=True)


def _sanitize_local_key(key: str) -> str:
    """Basic path sanitization to keep local storage confined."""
    normalized = key.replace("..", "").strip().lstrip("/")
    return normalized or "unnamed"


def _resolve_local_path(key: str) -> Path:
    safe_key = _sanitize_local_key(key)
    return LOCAL_STORAGE_ROOT / safe_key


def save_bytes_to_local_storage(
    file_content: bytes,
    relative_key: str,
    metadata: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """
    Save bytes to the local storage directory when S3 is unavailable.

    Args:
        file_content: File content as bytes
        relative_key: Path relative to LOCAL_STORAGE_ROOT
        metadata: Optional metadata (currently unused, reserved for future persistence)
    """
    try:
        local_path = _resolve_local_path(relative_key)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(file_content)

        return {
            "success": True,
            "storage": "local",
            "key": relative_key,
            "path": str(local_path)
        }
    except Exception as exc:
        return {
            "success": False,
            "error": f"Local storage error: {exc}"
        }

# S3 Configuration
S3_BUCKET = 'agentnomics-files-20251007-222827'
S3_REGION = 'us-west-2'


def get_s3_client():
    """
    Get configured S3 client
    Uses AWS credentials from environment or ~/.aws/credentials
    """
    return boto3.client('s3', region_name=S3_REGION)


def upload_file_to_s3(
    local_path: str,
    s3_key: str,
    bucket: str = S3_BUCKET,
    metadata: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """
    Upload a file to S3

    Args:
        local_path: Path to local file
        s3_key: S3 object key (e.g., "reports/my_file.csv")
        bucket: S3 bucket name
        metadata: Optional metadata to attach to object

    Returns:
        {
            "success": bool,
            "s3_key": str,
            "s3_url": str,
            "file_size": int,
            "error": str (if failed)
        }
    """
    try:
        s3_client = get_s3_client()
        file_path = Path(local_path)

        if not file_path.exists():
            return {
                "success": False,
                "error": f"File not found: {local_path}"
            }

        # Get file size
        file_size = file_path.stat().st_size

        # Prepare extra args
        extra_args = {}
        if metadata:
            extra_args['Metadata'] = metadata

        # Upload file
        s3_client.upload_file(
            str(file_path),
            bucket,
            s3_key,
            ExtraArgs=extra_args if extra_args else None
        )

        # Generate URL
        s3_url = f"https://{bucket}.s3.{S3_REGION}.amazonaws.com/{s3_key}"

        return {
            "success": True,
            "s3_key": s3_key,
            "s3_url": s3_url,
            "file_size": file_size
        }

    except ClientError as e:
        return {
            "success": False,
            "error": f"S3 upload failed: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Upload error: {e}"
        }


def get_bytes_from_local_storage(relative_key: str) -> Dict[str, Any]:
    """Retrieve bytes from the local storage directory."""
    try:
        local_path = _resolve_local_path(relative_key)
        data = local_path.read_bytes()
        return {
            "success": True,
            "content": data,
            "content_type": "application/octet-stream",
            "path": str(local_path)
        }
    except FileNotFoundError:
        return {
            "success": False,
            "error": f"Local file not found: {relative_key}"
        }
    except Exception as exc:
        return {
            "success": False,
            "error": f"Local read error: {exc}"
        }


def upload_bytes_to_s3(
    file_content: bytes,
    s3_key: str,
    bucket: str = S3_BUCKET,
    content_type: str = 'application/octet-stream',
    metadata: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """
    Upload bytes directly to S3 (without saving to disk first)

    Args:
        file_content: File content as bytes
        s3_key: S3 object key (e.g., "reports/my_file.csv")
        bucket: S3 bucket name
        content_type: MIME type of the file
        metadata: Optional metadata to attach to object

    Returns:
        {
            "success": bool,
            "s3_key": str,
            "s3_url": str,
            "file_size": int,
            "error": str (if failed)
        }
    """
    try:
        s3_client = get_s3_client()

        # Get file size
        file_size = len(file_content)

        # Prepare extra args
        extra_args = {'ContentType': content_type}
        if metadata:
            extra_args['Metadata'] = metadata

        # Upload bytes
        s3_client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=file_content,
            **extra_args
        )

        # Generate URL
        s3_url = f"https://{bucket}.s3.{S3_REGION}.amazonaws.com/{s3_key}"

        return {
            "success": True,
            "s3_key": s3_key,
            "s3_url": s3_url,
            "file_size": file_size
        }

    except ClientError as e:
        return {
            "success": False,
            "error": f"S3 upload failed: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Upload error: {e}"
        }


def download_file_from_s3(
    s3_key: str,
    local_path: str,
    bucket: str = S3_BUCKET
) -> Dict[str, Any]:
    """
    Download a file from S3

    Args:
        s3_key: S3 object key
        local_path: Path to save file locally
        bucket: S3 bucket name

    Returns:
        {
            "success": bool,
            "local_path": str,
            "file_size": int,
            "error": str (if failed)
        }
    """
    try:
        s3_client = get_s3_client()

        # Download file
        s3_client.download_file(bucket, s3_key, local_path)

        # Get file size
        file_size = Path(local_path).stat().st_size

        return {
            "success": True,
            "local_path": local_path,
            "file_size": file_size
        }

    except ClientError as e:
        return {
            "success": False,
            "error": f"S3 download failed: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Download error: {e}"
        }


def get_file_from_s3(
    s3_key: str,
    bucket: str = S3_BUCKET
) -> Dict[str, Any]:
    """
    Get file contents from S3 without downloading to disk

    Args:
        s3_key: S3 object key
        bucket: S3 bucket name

    Returns:
        {
            "success": bool,
            "content": bytes,
            "content_type": str,
            "error": str (if failed)
        }
    """
    try:
        if bucket == 'local' or s3_key.startswith('local://') or s3_key.startswith('local/'):
            relative_key = s3_key[8:] if s3_key.startswith('local://') else s3_key
            return get_bytes_from_local_storage(relative_key)

        s3_client = get_s3_client()

        # Get object
        response = s3_client.get_object(Bucket=bucket, Key=s3_key)

        return {
            "success": True,
            "content": response['Body'].read(),
            "content_type": response.get('ContentType', 'application/octet-stream'),
            "metadata": response.get('Metadata', {})
        }

    except ClientError as e:
        return {
            "success": False,
            "error": f"S3 get failed: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Get error: {e}"
        }


def check_file_exists(
    s3_key: str,
    bucket: str = S3_BUCKET
) -> bool:
    """
    Check if file exists in S3

    Args:
        s3_key: S3 object key
        bucket: S3 bucket name

    Returns:
        True if file exists, False otherwise
    """
    try:
        s3_client = get_s3_client()
        s3_client.head_object(Bucket=bucket, Key=s3_key)
        return True
    except ClientError:
        return False


def delete_file_from_s3(
    s3_key: str,
    bucket: str = S3_BUCKET
) -> Dict[str, Any]:
    """
    Delete a file from S3

    Args:
        s3_key: S3 object key
        bucket: S3 bucket name

    Returns:
        {
            "success": bool,
            "error": str (if failed)
        }
    """
    try:
        s3_client = get_s3_client()
        s3_client.delete_object(Bucket=bucket, Key=s3_key)

        return {"success": True}

    except ClientError as e:
        return {
            "success": False,
            "error": f"S3 delete failed: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Delete error: {e}"
        }


def list_files_in_s3(
    prefix: str = "",
    bucket: str = S3_BUCKET
) -> Dict[str, Any]:
    """
    List files in S3 with optional prefix filter

    Args:
        prefix: S3 key prefix (e.g., "reports/")
        bucket: S3 bucket name

    Returns:
        {
            "success": bool,
            "files": [{"key": str, "size": int, "last_modified": datetime}, ...],
            "error": str (if failed)
        }
    """
    try:
        s3_client = get_s3_client()

        response = s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix)

        if 'Contents' not in response:
            return {
                "success": True,
                "files": []
            }

        files = [
            {
                "key": obj['Key'],
                "size": obj['Size'],
                "last_modified": obj['LastModified'].isoformat()
            }
            for obj in response['Contents']
        ]

        return {
            "success": True,
            "files": files
        }

    except ClientError as e:
        return {
            "success": False,
            "error": f"S3 list failed: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"List error: {e}"
        }


def generate_presigned_url(
    s3_key: str,
    bucket: str = S3_BUCKET,
    expiration: int = 3600
) -> Dict[str, Any]:
    """
    Generate a presigned URL for temporary access to S3 object

    Args:
        s3_key: S3 object key
        bucket: S3 bucket name
        expiration: URL expiration time in seconds (default: 1 hour)

    Returns:
        {
            "success": bool,
            "url": str,
            "expires_in": int,
            "error": str (if failed)
        }
    """
    try:
        s3_client = get_s3_client()

        url = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket, 'Key': s3_key},
            ExpiresIn=expiration
        )

        return {
            "success": True,
            "url": url,
            "expires_in": expiration
        }

    except ClientError as e:
        return {
            "success": False,
            "error": f"Presigned URL generation failed: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"URL generation error: {e}"
        }


def calculate_s3_etag(file_path: str, chunk_size: int = 8 * 1024 * 1024) -> str:
    """
    Calculate S3 ETag for a file (for multipart uploads)

    Args:
        file_path: Path to file
        chunk_size: Chunk size for multipart calculation (default: 8MB)

    Returns:
        ETag string
    """
    md5s = []

    with open(file_path, 'rb') as f:
        while True:
            data = f.read(chunk_size)
            if not data:
                break
            md5s.append(hashlib.md5(data))

    if len(md5s) == 1:
        return md5s[0].hexdigest()

    digests = b''.join(m.digest() for m in md5s)
    new_md5 = hashlib.md5(digests)
    return f"{new_md5.hexdigest()}-{len(md5s)}"
