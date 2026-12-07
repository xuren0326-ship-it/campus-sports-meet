"""用正则表达式校验学号，并从正文、通知和日志中提取字段。

学生任务：补全本文件中标注 TODO 的函数，其余代码已提供。
"""
import re
from collections import Counter
from datetime import date, datetime



# 学号：S-四位年份-三位流水号，只接受半角数字。
STUDENT_ID = re.compile(r"S-[0-9]{4}-[0-9]{3}")

# 成绩的四种写法。数值统一换算成秒（径赛）或米（田赛）。
# 秒、米后面的小数部分按十进制理解：11秒32 是 11.32，11秒8 是 11.8。
PLAIN_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]{1,2})?")
MINUTE_SECOND = re.compile(
    r"(?P<minutes>[0-9]+):(?P<seconds>[0-9]{2})(?:\.(?P<fraction>[0-9]{1,2}))?"
)
CHINESE_SECOND = re.compile(
    r"(?:(?P<minutes>[0-9]+)分)?(?P<seconds>[0-9]{1,2})秒(?P<fraction>[0-9]{1,2})"
)
CHINESE_METER = re.compile(r"(?P<meters>[0-9]+)米(?P<fraction>[0-9]{1,2})")

# 秩序册正文中的比赛日期和积分规则。
RULE_DATE = re.compile(
    r"比赛日期[ \t]*[:：][ \t]*(?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})"
)
RULE_POINTS = re.compile(
    r"第[ \t]*(?P<rank>[0-9]+)[ \t]*名[ \t]*(?P<points>[0-9]+)[ \t]*分"
)

# 成绩公告正文：项目行和成绩行。
ANNOUNCEMENT_EVENT = re.compile(r"项目[ \t]*[:：][ \t]*(?P<event>\S+)")
ANNOUNCEMENT_LINE = re.compile(
    r"(?P<student_id>S-[0-9]{4}-[0-9]{3})[ \t]+(?P<name>\S+)[ \t]+"
    r"(?P<class_name>\S+)[ \t]+(?P<result>\S+)"
)

# 更正通知中的一行。
NOTICE_LINE = re.compile(
    r"(?P<student_id>S-[0-9]{4}-[0-9]{3})[ \t]+(?P<event>\S+)[ \t]+成绩由[ \t]*"
    r"(?P<old>[0-9]+(?:\.[0-9]{1,2})?)[ \t]*更正为[ \t]*(?P<new>[0-9]+(?:\.[0-9]{1,2})?)"
)

# 检录日志中的一行：时间 级别 event=项目 status=状态。
LOG_LINE = re.compile(
    r"(?P<time>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})"
    r"[ \t]+(?P<level>INFO|WARNING|ERROR)[ \t]+event=(?P<event>\S+)"
    r"[ \t]+status=(?P<status>OK|FAILED)"
)

# 11 位手机号，前后不能再接其他数字。
PHONE = re.compile(
    r"(?<![0-9])(?P<head>1[3-9][0-9])[0-9]{4}(?P<tail>[0-9]{4})(?![0-9])"
)


def is_student_id(text):
    """判断文本是否为合法学号。

    提示：先把 text 转成字符串并去掉首尾空白，再用 STUDENT_ID.fullmatch() 判断。
    """
    # TODO 8
    cleaned = str(text).strip()
    match = STUDENT_ID.fullmatch(cleaned)
    return match is not None

def parse_result_text(text):
    """把成绩文字换算成数值（径赛为秒，田赛为米）。

    支持四种写法：11.32、2:05.30、11秒32、2分05秒30、6米42。
    秒和米后面的小数按十进制理解，11秒8 是 11.8。
    文字为空、无法识别或数值不大于 0 时抛出 ValueError。

    提示：依次用四个正则常量 fullmatch()。分:秒 换算为 分×60+秒；
    秒和米后面的数字拼成 "整数.小数" 后再用 float() 转换。
    """
    # TODO 9
    cleaned = str(text).strip()
    if PLAIN_NUMBER.fullmatch(cleaned):
        value = float(cleaned)
        if value <= 0:
            raise ValueError("成绩必须大于 0")
        return value


    match = MINUTE_SECOND.fullmatch(cleaned)
    if match:
        minutes = int(match.group("minutes"))
        seconds = int(match.group("seconds"))
        fraction = match.group("fraction") or "0"
        value = minutes * 60 + float(f"{seconds}.{fraction}")
        if value <= 0:
            raise ValueError("成绩必须大于 0")
        return value
    match = CHINESE_SECOND.fullmatch(cleaned)
    if match:
        minutes = int(match.group("minutes") or "0")
        seconds = match.group("seconds")
        fraction = match.group("fraction")
        value = minutes * 60 + float(f"{seconds}.{fraction}")
        if value <= 0:
            raise ValueError("成绩必须大于 0")
        return value
    match = CHINESE_METER.fullmatch(cleaned)
    if match:
        meters = match.group("meters")
        fraction = match.group("fraction")
        value = float(f"{meters}.{fraction}")
        if value <= 0:
            raise ValueError("成绩必须大于 0")
        return value
    raise ValueError(f"无法识别成绩：{text}")

def parse_rules(text):
    """从秩序册正文提取比赛日期和积分规则。

    返回 {"比赛日期": "YYYY-MM-DD", "积分": {名次: 积分, ...}}。
    缺少日期、日期不存在或缺少积分规则时抛出 ValueError。

    提示：用 RULE_DATE.search() 找日期，再用 date.fromisoformat() 检查日期是否存在；
    用 RULE_POINTS.finditer() 逐个取出名次和积分，组成 {int: int} 字典。
    """
    found = RULE_DATE.search(text)
    if not found:
        raise ValueError("缺少比赛日期")
    day = found.group("date")
    try:
        date.fromisoformat(day)
    except ValueError as error:
        raise ValueError("比赛日期不存在") from error
    points = {int(m["rank"]): int(m["points"]) for m in RULE_POINTS.finditer(text)}
    if not points:
        raise ValueError("缺少积分规则")
    return {"比赛日期": day, "积分": points}


def parse_announcement(text):
    """从成绩公告正文提取项目名称和成绩行。

    返回 {"event": 项目名称, "results": [成绩行字典, ...]}。
    每个成绩行字典包含 student_id、name、class_name、result 和行号 line。
    正文缺少项目行时抛出 ValueError。

    提示：先用 re.sub() 把行内的制表符和不间断空格统一成一个空格；
    用 ANNOUNCEMENT_EVENT.search() 找项目名称；再逐行用 ANNOUNCEMENT_LINE.fullmatch()，
    命中时把 groupdict() 和行号 line 放进结果列表。
    """
    text = re.sub(r"[\t\u00a0]+", " ", text)
    event = ANNOUNCEMENT_EVENT.search(text)
    if not event:
        raise ValueError("缺少项目名称")
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        match = ANNOUNCEMENT_LINE.fullmatch(line.strip())
        if match:
            rows.append({**match.groupdict(), "line": number})
    return {"event": event["event"], "results": rows}


def parse_notice(text):
    """从更正通知中逐行提取更正，返回字典列表。

    每个字典包含 student_id、event、old、new 和行号 line。

    提示：逐行用 NOTICE_LINE.fullmatch()，命中时把 groupdict() 和行号 line 放进列表。
    """
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        match = NOTICE_LINE.fullmatch(re.sub(r"[\t\u00a0]+", " ", line).strip())
        if match:
            rows.append({**match.groupdict(), "line": number})
    return rows


def parse_log(path):
    """选做：逐行解析检录日志。

    返回 {"解析成功": 行数, "异常行": [行号, ...], "失败次数": {项目: 次数, ...}}。
    格式不符合约定或时间无效的行记入异常行。

    提示：逐行用 LOG_LINE.fullmatch()；时间用 datetime.fromisoformat() 检查；
    失败次数用 collections.Counter 统计。
    """
    # 选做
    count = 0
    errors = []
    failures = Counter()
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            match = LOG_LINE.fullmatch(line.strip())
            if not match:
                errors.append(number)
                continue
            try:
                datetime.fromisoformat(match["time"])
            except ValueError:
                errors.append(number)
                continue
            count += 1
            if match["status"] == "FAILED":
                failures[match["event"]] += 1
    return {"解析成功": count, "异常行": errors, "失败次数": dict(failures)}


def mask_phone(text):
    """选做：把文本中的手机号中间四位替换成星号，返回 (新文本, 替换次数)。

    提示：用 PHONE.subn()；替换文字里用第 12 章介绍的“反斜杠 g 组名”写法
    取回头三位和后四位，中间写四个星号。
    """
    # 选做
    return PHONE.subn(r"\g<head>****\g<tail>", text)
