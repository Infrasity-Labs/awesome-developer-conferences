"""Clean duplicate rows out of README.md.

Kept as a standalone entry point for the historical root-level script. The
actual dedup lives in dedupe_events.clean_file(), which uses the shared
fetchers.config.event_deduplication_key() so README cleanup and aggregate.py
agree on what counts as a duplicate.
"""
from dedupe_events import clean_file

README = 'README.md'


def clean_readme():
    removed = clean_file(README)
    print(f"\nTotal duplicates removed: {removed}")
    return removed


if __name__ == '__main__':
    clean_readme()
