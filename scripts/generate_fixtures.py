from pathlib import Path

from docx import Document
from openpyxl import Workbook


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


def build_xlsx():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "合成企业"
    sheet.append(["source_record_id", "legal_name", "country_code", "region", "qualification"])
    sheet.append(["DEMO-X001", "澄明装备示例有限公司", "CN", "上海市", "合成名单样例"])
    sheet.append([None, None, None, None, None])
    sheet.append(["DEMO-X002", "星野软件示例有限公司", "CN", "广东省", "=1+1"])
    sheet.append(["DEMO-X003", "超长字段示例有限公司", "CN", "浙江省", "长" * 10001])
    workbook.save(FIXTURES / "demo_companies.xlsx")


def build_docx():
    document = Document()
    document.core_properties.title = "合成公告样例"
    table = document.add_table(rows=1, cols=4)
    for cell, text in zip(table.rows[0].cells, ["序号", "企业名称", "所在区", "名单批次"]):
        cell.text = text
    for values in [
        ["DEMO-D001", "远岫生物示例有限公司", "海淀区", "合成第一批"],
        ["DEMO-D002", "临川材料示例有限公司", "浦东新区", "合成第一批"],
    ]:
        cells = table.add_row().cells
        for cell, text in zip(cells, values):
            cell.text = text
    document.save(FIXTURES / "demo_announcement.docx")


build_xlsx()
build_docx()
