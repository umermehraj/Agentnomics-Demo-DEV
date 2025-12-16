"""
Upload Existing CSV Files to S3

This script uploads all CSV files referenced in the reports table to S3.
It updates the database with S3 metadata after successful uploads.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import hashlib

# Load environment
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Import S3 utilities and models
from s3_utils import upload_file_to_s3, S3_BUCKET, S3_REGION
from models_phase1 import Report

# Database connection
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')

DATABASE_URL = f'postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}'

def calculate_file_hash(file_path):
    """Calculate SHA-256 hash of file"""
    sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b''):
            sha256.update(chunk)
    return sha256.hexdigest()


def find_csv_file(filename):
    """
    Try to locate CSV file in various possible locations
    """
    possible_paths = [
        Path("reports") / filename,
        Path("../reports") / filename,
        Path("../frontend/public/reports") / filename,
        Path("../frontend/build/reports") / filename,
        Path("/reports") / filename,
        Path(filename)
    ]

    for path in possible_paths:
        if path.exists():
            return path

    return None


def upload_reports():
    """
    Upload all reports to S3 and update database
    """
    print("=" * 70)
    print("UPLOADING REPORTS TO S3")
    print("=" * 70)
    print(f"Target Bucket: {S3_BUCKET}")
    print(f"Region: {S3_REGION}")
    print("=" * 70)

    # Create database session
    engine = create_engine(DATABASE_URL)
    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        # Get all reports
        reports = session.query(Report).all()
        print(f"\nFound {len(reports)} reports in database\n")

        success_count = 0
        skip_count = 0
        error_count = 0

        for report in reports:
            print(f"Processing: {report.title}")
            print(f"  Original filename: {report.original_filename}")
            print(f"  S3 key: {report.s3_key}")

            # Find the file
            file_path = find_csv_file(report.original_filename)

            if not file_path:
                print(f"  ⚠️  File not found locally, skipping")
                skip_count += 1
                continue

            print(f"  Found at: {file_path}")

            # Calculate file hash and size
            file_size = file_path.stat().st_size
            file_hash = calculate_file_hash(file_path)

            # Prepare metadata
            metadata = {
                'report_id': str(report.id),
                'report_title': report.title,
                'original_filename': report.original_filename
            }

            # Upload to S3
            result = upload_file_to_s3(
                local_path=str(file_path),
                s3_key=report.s3_key,
                bucket=S3_BUCKET,
                metadata=metadata
            )

            if result['success']:
                print(f"  ✅ Uploaded to S3")
                print(f"     Size: {file_size:,} bytes")
                print(f"     Hash: {file_hash[:16]}...")

                # Update database record
                report.file_size_bytes = file_size
                report.file_hash = file_hash
                session.commit()

                success_count += 1
            else:
                print(f"  ❌ Upload failed: {result.get('error')}")
                error_count += 1

            print()

        print("=" * 70)
        print("UPLOAD SUMMARY")
        print("=" * 70)
        print(f"Total reports: {len(reports)}")
        print(f"✅ Successfully uploaded: {success_count}")
        print(f"⚠️  Skipped (not found): {skip_count}")
        print(f"❌ Failed: {error_count}")
        print("=" * 70)

    except Exception as e:
        print(f"\n❌ Error during upload: {e}")
        import traceback
        traceback.print_exc()
        session.rollback()
        sys.exit(1)

    finally:
        session.close()


def verify_uploads():
    """
    Verify that uploaded files are accessible in S3
    """
    print("\n" + "=" * 70)
    print("VERIFYING S3 UPLOADS")
    print("=" * 70)

    from s3_utils import check_file_exists

    engine = create_engine(DATABASE_URL)
    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        reports = session.query(Report).all()

        verified_count = 0
        missing_count = 0

        for report in reports:
            exists = check_file_exists(report.s3_key, S3_BUCKET)

            if exists:
                print(f"✅ {report.s3_key}")
                verified_count += 1
            else:
                print(f"❌ {report.s3_key} - NOT FOUND")
                missing_count += 1

        print("\n" + "=" * 70)
        print("VERIFICATION SUMMARY")
        print("=" * 70)
        print(f"✅ Verified in S3: {verified_count}")
        print(f"❌ Missing from S3: {missing_count}")
        print("=" * 70)

    finally:
        session.close()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Upload reports to S3')
    parser.add_argument('--verify-only', action='store_true',
                        help='Only verify existing uploads, do not upload')

    args = parser.parse_args()

    if args.verify_only:
        verify_uploads()
    else:
        # Confirm before proceeding
        response = input("\nThis will upload all reports to S3. Continue? (yes/no): ")
        if response.lower() != 'yes':
            print("Upload cancelled.")
            sys.exit(0)

        upload_reports()

        # Verify after upload
        print("\n")
        verify_uploads()
