#!/usr/bin/env python3
"""Report exact firmware/group conclusions from the current GitHub run.

The caller passes the discovery matrix and the fully paginated Actions job list.
A missing, failed, skipped or cancelled job never counts as a passing case.
No firmware or logs are processed by this reporting helper.
"""
import argparse
import collections
import json
from pathlib import Path

def name(row):
    return "compatible ({version}, {channel}, {group})".format(**row)

def legacy_full_name(row):
    return "compatible ({version}, {channel}, {key}, {group})".format(**row)

def legacy_name(row):
    full=legacy_full_name(row)
    return full if len(full)<=100 else full[:97]+"..."

def summarize(matrix,jobs):
    expected=matrix["include"]
    if not expected or len({name(row) for row in expected}) != len(expected):
        raise ValueError("empty or duplicate expected jobs")
    by_name=collections.defaultdict(list)
    for job in jobs:
        by_name[job["name"]].append(job)
    rows=[]
    consumed=set()
    for row in expected:
        choices={name(row),legacy_full_name(row),legacy_name(row)}
        matching=[job for title in choices for job in by_name.get(title,[])]
        if any(title in consumed for title in choices):
            raise ValueError("ambiguous legacy job mapping")
        consumed.update(choices)
        if len(matching)>1:
            raise ValueError("ambiguous job "+name(row))
        job=matching[0] if matching else {}
        status=job.get("status","missing")
        conclusion=job.get("conclusion") if status=="completed" else None
        rows.append({**row,"job_id":job.get("id"),"status":status,
                     "conclusion":conclusion,"pass":conclusion=="success"})
    extras=set(k for k in by_name if k.startswith("compatible ("))-consumed
    if extras:raise ValueError("unexpected matrix job(s): "+", ".join(sorted(extras)))
    counts=collections.Counter("pass" if row["pass"] else row["conclusion"] or row["status"] for row in rows)
    objects=collections.defaultdict(list)
    for row in rows:objects[row["key"]].append(row["pass"])
    return {"jobs_expected":len(rows),"firmware_objects":len(objects),
            "objects_all_groups_passed":sum(all(x) for x in objects.values()),
            "counts":dict(sorted(counts.items())),"rows":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("matrix",type=Path)
    p.add_argument("jobs",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    report=summarize(json.loads(a.matrix.read_text()),json.loads(a.jobs.read_text()))
    a.output.write_text(json.dumps(report,indent=2)+"\n")
    print("### Exact firmware qualification")
    print(f'{report["objects_all_groups_passed"]}/{report["firmware_objects"]} firmware objects passed every selected group.')
    print(f'{report["jobs_expected"]} scheduled matrix jobs: '+', '.join(f'{v} {k}' for k,v in report["counts"].items()))
    print()
    print("| Channel | Version | Group | Result | Job |")
    print("| --- | --- | --- | --- | --- |")
    for row in report["rows"]:
        print(f'| {row["channel"]} | {row["version"]} | {row["group"]} | {row["conclusion"] or row["status"]} | {row["job_id"] or "—"} |')

if __name__=="__main__":main()
