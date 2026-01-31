#!/usr/bin/env python3
"""Generic, parameterized ingestion script for PySpark.

Example usage:
  python scripts/pyspark_generic_ingest.py \
    --input-path data/customer_churn_data.csv \
    --input-format csv \
    --read-option header=true \
    --read-option inferSchema=true \
    --output-type parquet \
    --output-path data/processed/churn \
    --output-format parquet \
    --mode overwrite

JDBC usage:
  python scripts/pyspark_generic_ingest.py \
    --input-path data/customer_churn_data.csv \
    --input-format csv \
    --read-option header=true \
    --output-type jdbc \
    --jdbc-url jdbc:postgresql://localhost:5432/churn_dw \
    --jdbc-table staging.churn_raw \
    --jdbc-user airflow \
    --jdbc-password airflow \
    --mode overwrite
"""
from __future__ import annotations

import argparse
from typing import Dict, List

from pyspark.sql import SparkSession


def parse_kv_list(items: List[str]) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"Invalid option '{item}'. Expected key=value format.")
        key, value = item.split("=", 1)
        parsed[key.strip()] = value.strip()
    return parsed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generic parameterized PySpark ingestion")
    parser.add_argument("--input-path", required=True, help="Input file or directory path")
    parser.add_argument(
        "--input-format",
        required=True,
        choices=["csv", "json", "parquet", "orc", "avro"],
        help="Input format",
    )
    parser.add_argument(
        "--read-option",
        action="append",
        default=[],
        help="Input option in key=value format (can be repeated)",
    )
    parser.add_argument(
        "--output-type",
        required=True,
        choices=["parquet", "delta", "csv", "json", "orc", "avro", "jdbc"],
        help="Output type/connector",
    )
    parser.add_argument("--output-path", help="Output path for file-based sinks")
    parser.add_argument("--output-format", help="Output format for file-based sinks")
    parser.add_argument(
        "--write-option",
        action="append",
        default=[],
        help="Output option in key=value format (can be repeated)",
    )
    parser.add_argument(
        "--partition-by",
        default="",
        help="Comma-separated column list to partition by",
    )
    parser.add_argument(
        "--mode",
        default="append",
        choices=["append", "overwrite", "ignore", "error", "errorifexists"],
        help="Write mode",
    )
    parser.add_argument("--jdbc-url", help="JDBC URL for JDBC sink")
    parser.add_argument("--jdbc-table", help="Target table for JDBC sink")
    parser.add_argument("--jdbc-user", help="JDBC user")
    parser.add_argument("--jdbc-password", help="JDBC password")
    parser.add_argument(
        "--app-name",
        default="generic-pyspark-ingestion",
        help="Spark application name",
    )
    return parser.parse_args()


def build_spark_session(app_name: str) -> SparkSession:
    return SparkSession.builder.appName(app_name).getOrCreate()


def main() -> None:
    args = parse_args()
    read_options = parse_kv_list(args.read_option)
    write_options = parse_kv_list(args.write_option)

    spark = build_spark_session(args.app_name)

    df = spark.read.format(args.input_format).options(**read_options).load(args.input_path)

    partition_cols = [col.strip() for col in args.partition_by.split(",") if col.strip()]

    if args.output_type == "jdbc":
        missing = [
            name
            for name, value in {
                "--jdbc-url": args.jdbc_url,
                "--jdbc-table": args.jdbc_table,
                "--jdbc-user": args.jdbc_user,
                "--jdbc-password": args.jdbc_password,
            }.items()
            if not value
        ]
        if missing:
            raise ValueError(f"Missing required JDBC args: {', '.join(missing)}")

        jdbc_options = {
            "url": args.jdbc_url,
            "dbtable": args.jdbc_table,
            "user": args.jdbc_user,
            "password": args.jdbc_password,
            **write_options,
        }
        df.write.format("jdbc").mode(args.mode).options(**jdbc_options).save()
    else:
        if not args.output_path:
            raise ValueError("--output-path is required for file-based outputs")

        output_format = args.output_format or args.output_type
        writer = df.write.format(output_format).mode(args.mode).options(**write_options)
        if partition_cols:
            writer = writer.partitionBy(*partition_cols)
        writer.save(args.output_path)

    spark.stop()


if __name__ == "__main__":
    main()
