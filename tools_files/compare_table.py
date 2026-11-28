#!/usr/bin/env python3

import argparse
import sys
from pathlib import Path
from tempfile import mkdtemp

import pandas as pd


def main():
    parser = argparse.ArgumentParser(
        description="按行顺序比较两份 TSV，在当前目录为每次比较生成独立的结果目录。",
        epilog="示例：compare_table.py old.tsv new.tsv --showcol ID Sample",
    )
    parser.add_argument("infiles", nargs=2, metavar="TSV", help="待比较的两个文件")
    parser.add_argument("-s", "--showcol", nargs="*", default=[], metavar="列名",
                        help="从第一个文件复制到结果中的定位列，放在文件参数之后")
    args = parser.parse_args(None if len(sys.argv) > 1 else ["--help"])

    first, second = [pd.read_table(path, dtype=str, keep_default_na=False) for path in args.infiles]
    missing = set(args.showcol).difference(first.columns)
    if missing:
        parser.error("第一个文件缺少定位列：" + "、".join(sorted(missing)))

    shared = first.columns.intersection(second.columns, sort=False)
    if len(shared) and len(first) != len(second):
        parser.error(f"两个文件的行数不同（{len(first)} 和 {len(second)}），无法逐行比较")

    common = []
    diff = []
    report_columns = {column: first[column] for column in args.showcol}
    changed_rows = pd.Series(False, index=first.index)
    for column in shared:
        changed = first[column].ne(second[column])
        if not changed.any():
            common.append(column)
            continue

        diff.append(column)
        changed_rows |= changed
        diff_columns = {
            f"{column}_1": first[column],
            f"{column}_2": second[column],
            f"TEST-IS-DIFF: {column}": changed.map({True: "1", False: ""}),
        }
        overlap = report_columns.keys() & diff_columns.keys()
        if overlap:
            parser.error("结果中有重复的列名：" + "、".join(sorted(overlap)))
        report_columns.update(diff_columns)

    print(f"common: {common}")
    print(f"f1.special_col: {first.columns.difference(second.columns, sort=False).tolist()}")
    print(f"f2.special_col: {second.columns.difference(first.columns, sort=False).tolist()}")
    print(f"diff: {diff}")

    report = pd.DataFrame(report_columns, index=first.index)
    filtered = report.loc[changed_rows]
    output_dir = Path(mkdtemp(prefix="compare_table_", dir="."))
    for name, table in (("diff.tsv", report), ("diff_filter.tsv", filtered)):
        path = output_dir / name
        table.to_csv(path, index=False, sep="\t")
        print(f"to file: {path}")

    excel_path = output_dir / "diff_filter.xlsx"
    try:
        filtered.to_excel(excel_path, index=False)
    except (ImportError, ValueError) as error:
        if excel_path.exists():
            excel_path.unlink()
        print(f"Excel 导出失败，已保留 TSV：{error}", file=sys.stderr)
    else:
        print(f"to file: {excel_path}")


if __name__ == "__main__":
    main()
