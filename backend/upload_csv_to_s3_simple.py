"""
Simple script to upload all CSV files from frontend/public/reports/ to S3
"""
import os
from pathlib import Path
from s3_utils import upload_file_to_s3, list_files_in_s3, S3_BUCKET

def upload_all_csv_files():
    """Upload all CSV files to S3"""

    # Find CSV files
    reports_dir = Path(__file__).parent.parent / "frontend" / "public" / "reports"
    csv_files = list(reports_dir.glob("*.csv"))

    print(f"Found {len(csv_files)} CSV files in {reports_dir}\n")

    # Get existing files in S3
    print("Checking existing files in S3...")
    result = list_files_in_s3(prefix="reports/")
    existing_keys = set()
    if result['success']:
        existing_keys = {f['key'] for f in result['files']}
        print(f"Found {len(existing_keys)} existing files in S3\n")

    success_count = 0
    skip_count = 0
    error_count = 0

    for csv_file in csv_files:
        filename = csv_file.name
        s3_key = f"reports/{filename}"

        # Skip if already exists
        if s3_key in existing_keys:
            print(f"⏭️  Skipping {filename} (already in S3)")
            skip_count += 1
            continue

        print(f"📤 Uploading {filename}...")

        # Upload to S3
        result = upload_file_to_s3(
            local_path=str(csv_file),
            s3_key=s3_key,
            bucket=S3_BUCKET
        )

        if result['success']:
            print(f"   ✅ Uploaded ({result['file_size']:,} bytes)")
            success_count += 1
        else:
            print(f"   ❌ Failed: {result.get('error')}")
            error_count += 1

    print("\n" + "=" * 60)
    print("UPLOAD SUMMARY")
    print("=" * 60)
    print(f"Total CSV files: {len(csv_files)}")
    print(f"✅ Newly uploaded: {success_count}")
    print(f"⏭️  Skipped (already in S3): {skip_count}")
    print(f"❌ Failed: {error_count}")
    print("=" * 60)

if __name__ == '__main__':
    upload_all_csv_files()
