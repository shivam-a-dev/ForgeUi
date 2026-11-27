"""
ForgeUI Supabase & Local Data Reset Script.

Cleans up all project data to start fresh:
1. Truncates all project database tables (projects, messages, documents, collections, collection_files)
2. Truncates LangGraph workflow state checkpoints (checkpoints, checkpoint_blobs, checkpoint_writes)
3. Empties the Supabase storage bucket (forge-ui-documents)
4. Cleans local output directory and temporary files

Preserves:
- auth.users (your login credentials stay intact)
- database schemas and migration records
"""

import argparse
import os
import sys
from pathlib import Path

# Ensure apps/api root is on sys.path
api_root = Path(__file__).resolve().parent.parent
if str(api_root) not in sys.path:
    sys.path.insert(0, str(api_root))

import psycopg
from config import get_settings
from supabase import create_client


TABLES_TO_TRUNCATE = [
    "collection_files",
    "collections",
    "documents",
    "messages",
    "projects",
    "checkpoint_writes",
    "checkpoint_blobs",
    "checkpoints",
]


def clean_database(db_url: str):
    print("\n📦 Cleaning Supabase Database tables...")
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            # Check existing row counts
            for tbl in TABLES_TO_TRUNCATE:
                try:
                    cur.execute(f"SELECT count(*) FROM {tbl};")
                    count = cur.fetchone()[0]
                    print(f"  • {tbl}: {count} records")
                except Exception as e:
                    print(f"  • {tbl}: table not found or skipped ({e})")
                    conn.rollback()

            print("\n  Executing TRUNCATE CASCADE...")
            tables_csv = ", ".join(TABLES_TO_TRUNCATE)
            cur.execute(f"TRUNCATE TABLE {tables_csv} CASCADE;")
            conn.commit()
            print("  ✅ All project & checkpoint tables truncated successfully.")


def clean_storage(supabase_url: str, supabase_key: str, bucket_name: str):
    print(f"\n🗂️  Cleaning Supabase Storage bucket ('{bucket_name}')...")
    supabase = create_client(supabase_url, supabase_key)
    try:
        supabase.storage.empty_bucket(bucket_name)
        print(f"  ✅ Supabase storage bucket '{bucket_name}' emptied successfully.")
    except Exception as e:
        print(f"  ⚠️  Notice during storage empty: {e}")
        # Fallback: try listing and deleting
        try:
            items = supabase.storage.from_(bucket_name).list()
            files_to_remove = [item["name"] for item in items if item.get("name")]
            if files_to_remove:
                supabase.storage.from_(bucket_name).remove(files_to_remove)
                print(f"  ✅ Removed top-level items: {files_to_remove}")
        except Exception as inner_e:
            print(f"  ❌ Could not empty storage: {inner_e}")


def clean_local_artifacts(project_root: Path):
    print("\n🧹 Cleaning local temporary artifacts...")
    output_dir = project_root / "output"
    api_output_dir = project_root / "apps" / "api" / "output"

    for d in [output_dir, api_output_dir]:
        if d.exists() and d.is_dir():
            for f in d.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                    except Exception:
                        pass
            print(f"  ✅ Cleared files in {d.relative_to(project_root)}")

    forge_db = project_root / "apps" / "api" / "forge.db"
    if forge_db.exists() and forge_db.stat().st_size == 0:
        pass


def main():
    parser = argparse.ArgumentParser(
        description="Clean up Supabase database, storage, and local files for fresh ForgeUI projects."
    )
    parser.add_argument(
        "-y", "--yes", action="store_true", help="Skip confirmation prompt"
    )
    args = parser.parse_args()

    project_root = api_root.parent.parent

    print("=" * 60)
    print(" ForgeUI — Supabase & Environment Cleanup")
    print("=" * 60)
    print("This will remove:")
    print("  • All projects, chat messages, and collection records")
    print("  • All vector embeddings in the 'documents' table")
    print("  • All LangGraph workflow checkpoints in Postgres")
    print("  • All uploaded documents, logos & screenshots in Supabase Storage")
    print("  • Local preview renders in 'output/'")
    print("\nPreserved:")
    print("  • Supabase auth users & login credentials")
    print("  • Table schemas & migrations")
    print("=" * 60)

    if not args.yes:
        confirm = input("\nAre you sure you want to proceed? [y/N]: ").strip().lower()
        if confirm not in ["y", "yes"]:
            print("Operation cancelled. No changes were made.")
            sys.exit(0)

    settings = get_settings()

    # 1. Clean Database
    clean_database(settings.supabase_db_url)

    # 2. Clean Storage
    clean_storage(
        settings.supabase_url,
        settings.supabase_secret_key.get_secret_value(),
        settings.supabase_bucket,
    )

    # 3. Clean Local Artifacts
    clean_local_artifacts(project_root)

    print("\n✨ All clean! Supabase is reset and ready for fresh projects.")
    print("=" * 60)


if __name__ == "__main__":
    main()
