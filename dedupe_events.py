import re

import events_store
from fetchers import config


def _is_separator(line):
    """True for Markdown table separator rows like |---|---| or |:--|--:|."""
    line = line.strip()
    return line.startswith('|') and set(line) <= set('|-: ')


def _is_event_header(line):
    """True for the header of a table that holds events (Date and Location columns)."""
    cells = [c.strip().lower() for c in re.split(r'(?<!\\)\|', line)]
    return 'date' in cells and 'location' in cells


def event_from_row(line):
    """Parse a table row into the {'name', 'date', 'location'} shape the dedup key expects."""
    parts = re.split(r'(?<!\\)\|', line)
    if len(parts) < 5:
        return None

    # README rows may carry inline HTML (for example the "new" badge); it is
    # presentation, not part of the event's identity.
    name = re.sub(r'<[^>]+>', '', parts[1]).strip()
    return {
        'name': name,
        'date': parts[2].strip(),
        'location': parts[3].strip(),
    }


def clean_file(path):
    """Drop duplicate rows from the event tables in one Markdown file.

    Rows are compared with fetchers.config.event_deduplication_key(), the same
    key aggregate.py uses, so a duplicate means the same event name in the same
    month and place. Different editions of a recurring conference (other date
    or location) are kept.
    """
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')

    seen_keys = set()
    in_event_table = False
    new_lines = []
    removed_count = 0

    for i, line in enumerate(lines):
        stripped = line.strip()
        next_line = lines[i + 1] if i + 1 < len(lines) else ''

        # A header row is followed by a separator row; use it to scope dedup to
        # event tables, so region and country summary tables are left alone.
        if stripped.startswith('|') and _is_separator(next_line):
            in_event_table = _is_event_header(line)
            seen_keys.clear()
            new_lines.append(line)
            continue
        if not in_event_table or not stripped.startswith('|') or _is_separator(line):
            new_lines.append(line)
            continue

        event = event_from_row(line)
        if event is None:
            new_lines.append(line)
            continue

        key = config.event_deduplication_key(event)
        if key in seen_keys:
            removed_count += 1
            print(f"Removed duplicate: {event['name']} ({event['date']}, {event['location']})")
        else:
            seen_keys.add(key)
            new_lines.append(line)

    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(new_lines))
    return removed_count


def clean_events():
    removed = sum(clean_file(path) for path in events_store.event_files())
    print(f"\nTotal duplicates removed: {removed}")


if __name__ == '__main__':
    clean_events()
