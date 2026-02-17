#!/usr/bin/env python3
"""
数据库归档脚本

功能：
- 导出指定时间范围的消息到CSV
- 删除已归档的消息
- 执行VACUUM压缩数据库
"""
import argparse
import asyncio
import csv
import gzip
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path


def archive_messages(
    db_path: str,
    output_dir: str,
    days: int = 365,
    keep_days: int = 30,
    compress: bool = True
):
    """
    归档消息
    
    Args:
        db_path: 数据库路径
        output_dir: 输出目录
        days: 归档多少天前的数据
        keep_days: 保留最近多少天的数据
        compress: 是否压缩
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    cutoff_date = datetime.now() - timedelta(days=keep_days)
    cutoff_timestamp = cutoff_date.timestamp()  # Unix 时间戳
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 查询要归档的消息（使用 Unix 时间戳）
    cursor.execute(
        "SELECT * FROM messages WHERE timestamp < ?",
        (cutoff_timestamp,)
    )
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    
    if not rows:
        print(f"没有需要归档的消息（{cutoff_date.isoformat()}之前）")
        conn.close()
        return
    
    # 导出到CSV
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_name = f"messages_archive_{timestamp}.csv"
    csv_path = output_path / csv_name
    
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)
    
    print(f"已导出 {len(rows)} 条消息到 {csv_path}")
    
    # 压缩
    if compress:
        gz_path = csv_path.with_suffix('.csv.gz')
        with open(csv_path, 'rb') as f_in:
            with gzip.open(gz_path, 'wb') as f_out:
                f_out.writelines(f_in)
        csv_path.unlink()
        print(f"已压缩到 {gz_path}")
        csv_path = gz_path
    
    # 删除已归档的消息
    cursor.execute(
        "DELETE FROM messages WHERE timestamp < ?",
        (cutoff_timestamp,)
    )
    deleted = cursor.rowcount
    conn.commit()
    
    print(f"已删除 {deleted} 条消息")
    
    # VACUUM压缩
    print("正在压缩数据库...")
    cursor.execute("VACUUM")
    
    # 检查数据库大小
    cursor.execute("SELECT COUNT(*) FROM messages")
    remaining = cursor.fetchone()[0]
    
    conn.close()
    
    print(f"数据库中剩余 {remaining} 条消息")
    print("归档完成！")


def main():
    parser = argparse.ArgumentParser(description='数据库归档脚本')
    parser.add_argument(
        '--db', '-d',
        default='./data/bot.db',
        help='数据库路径'
    )
    parser.add_argument(
        '--output', '-o',
        default='./data/archive',
        help='归档输出目录'
    )
    parser.add_argument(
        '--keep-days', '-k',
        type=int,
        default=30,
        help='保留最近多少天的数据'
    )
    parser.add_argument(
        '--no-compress',
        action='store_true',
        help='不压缩归档文件'
    )
    
    args = parser.parse_args()
    
    archive_messages(
        db_path=args.db,
        output_dir=args.output,
        keep_days=args.keep_days,
        compress=not args.no_compress
    )


if __name__ == '__main__':
    main()
