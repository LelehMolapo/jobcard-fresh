#!/usr/bin/env python
import sys

# Force reload
for key in list(sys.modules.keys()):
    if key.startswith('app'):
        del sys.modules[key]

from app.models import JobCard

print("JobCard table columns:")
for col in JobCard.__table__.columns:
    print(f"  - {col.name}: {col.type}")

print(f"\nTotal columns: {len(list(JobCard.__table__.columns))}")
print(f"completed_at present: {'completed_at' in [c.name for c in JobCard.__table__.columns]}")
