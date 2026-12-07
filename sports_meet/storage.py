"""用 JSON 保存和读取处理结果，用 logging 记录运行情况。

学生任务：补全本文件中标注 TODO 的函数，其余代码已提供。
"""

import json
import logging


def setup_logging(log_path):
    """把日志追加写入指定文件。force=True 保证重复调用时改用新的日志文件。"""
    logging.basicConfig(
        filename=log_path,
        filemode="a",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        force=True,
    )


def save_snapshot(path, rows, issue_rows):
    """把明细行和异常行保存为 JSON 文件。

    提示：数据写成 {"成绩明细": rows, "异常清单": issue_rows}，
    再用 json.dump(数据, 文件, ensure_ascii=False, indent=2)。
    """
    with path.open("w", encoding="utf-8") as stream:
        json.dump({"成绩明细": rows, "异常清单": issue_rows}, stream, ensure_ascii=False, indent=2)


def load_snapshot(path):
    """读取 JSON 快照，返回 (明细行列表, 异常行列表)。

    文件不是合法 JSON 或缺少必要的键时抛出 ValueError。

    提示：用 json.load(文件) 读取；用 try/except 捕获 json.JSONDecodeError；
    读到的字典必须同时包含「成绩明细」和「异常清单」。
    """
    try:
        with path.open(encoding="utf-8") as stream:
            data = json.load(stream)
    except (json.JSONDecodeError, UnicodeError) as error:
        raise ValueError("快照已损坏") from error
    except OSError as error:
        raise ValueError(f"无法读取快照：{error}") from error
    if not isinstance(data, dict) or any(
        not isinstance(data.get(key), list) for key in ("成绩明细", "异常清单")
    ):
        raise ValueError("快照缺少必要的内容")
    return data["成绩明细"], data["异常清单"]
