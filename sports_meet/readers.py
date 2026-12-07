"""读取 Excel、Word、PDF 和 CSV 素材，保留来源位置。

学生任务：补全本文件中标注 TODO 的函数，其余代码已提供。
"""

import csv
import re

import pdfplumber
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

from .models import Issue
from .parsers import parse_announcement, parse_rules


def read_roster(path):
    """读取报名表的「报名」工作表，返回带 source 的字典列表。

    source 的格式为“报名表.xlsx 工作表 报名 第 N 行”，N 是 Excel 中的行号。

    提示：openpyxl 用 load_workbook(path, read_only=True, data_only=True) 打开，
    用 workbook["报名"] 取工作表，iter_rows(values_only=True) 逐行读取。
    第一行是表头；数据行用 dict(zip(表头, 值)) 组成字典并加上 source。
    跳过全空行；结束时用 workbook.close() 关闭。
    """
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        table = book["报名"].iter_rows(values_only=True)
        headers = next(table, ())
        return [
            {**dict(zip(headers, row)), "source": f"{path.name} 工作表 报名 第 {i} 行"}
            for i, row in enumerate(table, 2) if any(value not in (None, "") for value in row)
        ]
    finally:
        book.close()


def read_events(path):
    """读取秩序册，返回 (项目设置行列表, 正文规则字典)。

    source 的格式为“秩序册.docx 表 N 第 M 行”。

    提示：python-docx 用 Document(path) 打开，document.paragraphs 是段落，
    document.tables 是表格。先把全部段落文字拼起来交给 parse_rules()。
    再逐个表格找首个非空行作表头，只有表头含「项目编号」的表格才读取，
    其余表格跳过。数据行同样组成带 source 的字典。
    没有读到任何项目行时抛出 ValueError。
    """
    doc = Document(path)
    rules = parse_rules("\n".join(p.text for p in doc.paragraphs))
    records = []
    for t, table in enumerate(doc.tables, 1):
        headers = None
        for i, row in enumerate(table.rows, 1):
            cells = [cell.text.strip() for cell in row.cells]
            if not any(cells):
                continue
            if headers is None:
                if "项目编号" not in cells:
                    break
                headers = cells
                continue
            records.append({**dict(zip(headers, cells)), "source": f"{path.name} 表 {t} 第 {i} 行"})
    if not records:
        raise ValueError("没有读到任何项目行")
    return records, rules


def read_pdf_text(path):
    """读取文本型 PDF 成绩公告，返回带 source 的字典列表。

    每条记录包含学号、项目、成绩和 source。
    source 的格式为“成绩公告.pdf 第 P 页 第 N 行”。

    提示：pypdf 用 PdfReader(stream) 逐页读取，page.extract_text() 取正文。
    每页正文交给 parse_announcement()，再把每条成绩行换成统一的中文字段。
    """
    records = []
    with path.open("rb") as stream:
        for i, page in enumerate(PdfReader(stream).pages, 1):
            text = page.extract_text() or ""
            # 一页可以包含多个项目。保留原始页内行号。
            starts = [j for j, line in enumerate(text.splitlines()) if re.match(r"^\s*项目\s*[:：]", line)]
            lines = text.splitlines()
            if not starts:
                parse_announcement(text)
            for start, end in zip(starts, starts[1:] + [len(lines)]):
                section = parse_announcement("\n".join(lines[start:end]))
                for row in section["results"]:
                    records.append({
                        "学号": row["student_id"], "项目": section["event"],
                        "成绩": row["result"], "source": f"{path.name} 第 {i} 页 第 {start + row['line']} 行",
                    })
    return records


def read_pdf_table(path):
    """读取带边框表格的 PDF 成绩表，返回带 source 的字典列表。

    source 的格式为“成绩表.pdf 第 P 页 表 T 第 N 行”。

    提示：pdfplumber.open(path) 打开，page.extract_tables() 返回本页识别到的表格，
    每个表格是单元格列表的列表。首个非空行作表头，其余行组成带 source 的字典。
    """
    records = []
    with pdfplumber.open(path) as pdf:
        for page_number, page in enumerate(pdf.pages, 1):
            for table_number, table in enumerate(page.extract_tables(), 1):
                headers = None
                for row_number, row in enumerate(table, 1):
                    cells = [value.strip() if value is not None else None for value in row]
                    if not any(cells):
                        continue
                    if headers is None:
                        headers = cells
                        continue
                    source = f"{path.name} 第 {page_number} 页 表 {table_number} 第 {row_number} 行"
                    records.append({**dict(zip(headers, cells)), "source": source})
    return records


def read_csv(path):
    """读取 UTF-8 CSV 成绩文件，返回带 source 的字典列表。"""
    records = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            record = dict(row)
            record["source"] = f"{path.name} 第 {reader.line_num} 行"
            records.append(record)
    return records


RESULT_READERS = (
    ("成绩公告.pdf", read_pdf_text),
    ("成绩表.pdf", read_pdf_table),
    ("终点记录.csv", read_csv),
)


def read_all_results(folder):
    """依次读取三类成绩来源，返回 (原始记录列表, 文件级异常列表)。

    某个文件读取失败时记录异常，并继续处理后面的文件。
    """
    records, issues = [], []
    for filename, reader in RESULT_READERS:
        try:
            records.extend(reader(folder / filename))
        except Exception as error:
            issues.append(
                Issue("文件失败", filename, f"{type(error).__name__}：{error}")
            )
    return records, issues
