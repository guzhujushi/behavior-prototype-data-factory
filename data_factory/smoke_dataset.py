"""Actual Hugging Face datasets JSON and Parquet readback."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    from datasets import load_dataset
    reports = {}
    for extension, format_name in (("jsonl", "json"), ("parquet", "parquet")):
        files = [str(p) for p in sorted(args.directory.glob("*." + extension))
                 if extension != "jsonl" or p.stat().st_size]
        skipped_empty = 0
        if extension == "parquet":
            import pyarrow.parquet as pq
            nonempty = [file for file in files if pq.read_metadata(file).num_rows]
            skipped_empty = len(files) - len(nonempty)
            files = nonempty
        if not files:
            reports[format_name] = {"status": "NOT_RUN", "reason": "no nonempty file"}
            continue
        data = load_dataset(format_name, data_files=files, split="train")
        reports[format_name] = {"rows": len(data), "columns": data.column_names,
                                "first_sample_id": data[0]["sample_id"] if len(data) else None,
                                "empty_parquet_skipped": skipped_empty}
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
