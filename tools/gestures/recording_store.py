"""Keep a durable local recording before publishing into a synced dataset."""
import csv
import json
import os
from pathlib import Path
import tempfile
from collections import Counter
from uuid import uuid4


def read_rows(path, columns):
    if not path.exists() or not path.stat().st_size: return []
    with path.open(newline='', encoding='utf-8') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != columns: raise ValueError(f'Incompatible CSV header: {path}')
        rows = list(reader)
        if any(None in row or any(value is None for value in row.values()) for row in rows):
            raise ValueError(f'Incomplete CSV row: {path}')
        return rows


def merge_rows(*sources, columns):
    """Union recordings without multiplying rows shared by snapshots."""
    merged, counts = [], Counter()
    for rows in sources:
        encountered = Counter()
        for row in rows:
            key = tuple(str(row[col]) for col in columns)
            encountered[key] += 1
            if encountered[key] > counts[key]:
                merged.append(row); counts[key] += 1
    return merged


def atomic_csv(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', newline='', encoding='utf-8',
            dir=path.parent, prefix='.'+path.name+'-', suffix='.tmp', delete=False) as stream:
        temporary = Path(stream.name)
        try:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader(); writer.writerows(rows)
            stream.flush(); os.fsync(stream.fileno())
        except BaseException:
            stream.close(); temporary.unlink(missing_ok=True); raise
    try: os.replace(temporary, path)
    finally: temporary.unlink(missing_ok=True)


class RecordingStore:
    def __init__(self, targets, columns, root=None):
        base = Path(root) if root is not None else Path(os.environ.get('LOCALAPPDATA', tempfile.gettempdir()))/'SwarmGesture'/'recordings'
        self.folder = base/uuid4().hex
        self.folder.mkdir(parents=True)
        self.columns, self.targets = list(columns), {label:Path(path) for label,path in targets.items()}
        self.before = {label:read_rows(path, self.columns) for label,path in self.targets.items()}
        for label, rows in self.before.items(): atomic_csv(self.folder/(label+'-before.csv'), self.columns, rows)
        (self.folder/'targets.json').write_text(json.dumps({label:str(path.resolve()) for label,path in self.targets.items()},indent=2),encoding='utf-8')
        self.path = self.folder/'session.csv'
        self.stream = self.path.open('x', newline='', encoding='utf-8')
        self.writer = csv.DictWriter(self.stream, fieldnames=self.columns)
        self.writer.writeheader(); self.stream.flush(); os.fsync(self.stream.fileno())

    def append(self, row):
        if row['label'] not in self.targets: raise ValueError('Unexpected recording label')
        self.writer.writerow(row)
        self.stream.flush(); os.fsync(self.stream.fileno())

    def publish(self, expected):
        self.stream.close()
        journal = read_rows(self.path, self.columns)
        counts = Counter(row['label'] for row in journal)
        if counts != expected: raise RuntimeError(f'Local recording count mismatch. Files retained at {self.folder}')
        for label,path in self.targets.items():
            current = read_rows(path, self.columns)
            merged = merge_rows(self.before[label],current,
                [row for row in journal if row['label']==label],columns=self.columns)
            atomic_csv(path,self.columns,merged)
            if read_rows(path,self.columns) != merged:
                raise RuntimeError(f'Dataset readback mismatch. Recoverable session retained at {self.folder}')
        return counts
