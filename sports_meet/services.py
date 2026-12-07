"""报名和成绩的校验、去重、排名与查询。

学生任务：补全本文件中标注 TODO 的函数，其余代码已提供。
"""

from .models import Athlete, Event, Issue, Result
from .parsers import is_student_id, parse_result_text


def pick_field(record, names):
    """按顺序返回 record 中第一个存在的字段值。

    值统一转成去掉首尾空白的字符串；字段不存在或值为 None 时返回空字符串。
    """
    for name in names:
        if name in record:
            value = record[name]
            return "" if value is None else str(value).strip()
    return ""


def normalize_record(record):
    """把不同来源的字段名统一成 student_id、event、result 和 source。"""
    return {
        "student_id": pick_field(record, ("学号", "运动员编号")),
        "event": pick_field(record, ("项目", "项目名称")),
        "result": pick_field(record, ("成绩", "比赛成绩")),
        "source": record["source"],
    }


def find_event(events, event_name):
    """按项目名称查找项目对象，找不到时返回 None。"""
    for event in events.values():
        if event.name == event_name:
            return event
    return None


def build_events(rows):
    """把项目设置行转换成 {项目编号: Event}。"""
    events = {}
    for row in rows:
        event = Event.create(row)
        events[event.event_id] = event
    return events


def build_roster(records, events):
    """校验报名记录，返回 ({学号: Athlete}, 异常列表)。

    每条记录依次检查：学号格式、必填项、项目是否存在、性别是否相符、是否重复报名。
    任何一项不通过都记录一条「报名异常」并跳过该行。

    提示：用 pick_field() 取值，用 find_event() 按名称找项目。
    运动员第一次出现时创建 Athlete；用 athlete.event_ids 判断是否重复报名。
    """
    athletes, issues = {}, []
    for record in records:
        student_id, name, class_name, gender, event_name = (
            pick_field(record, (key,)) for key in ("学号", "姓名", "班级", "性别", "项目")
        )
        event = find_event(events, event_name)
        athlete = athletes.get(student_id)
        missing = next((key for key, value in (
            ("姓名", name), ("班级", class_name), ("性别", gender), ("项目", event_name)
        ) if not value), "")
        if not is_student_id(student_id):
            reason = "学号格式错误"
        elif missing:
            reason = f"必填项为空：{missing}"
        elif event is None:
            reason = "项目不存在"
        elif gender != event.gender:
            reason = "性别与项目不符"
        elif athlete and event.event_id in athlete.event_ids:
            reason = "重复报名"
        else:
            if athlete is None:
                athlete = Athlete(student_id, name, class_name, gender)
                athletes[student_id] = athlete
            athlete.event_ids.append(event.event_id)
            continue
        issues.append(Issue("报名异常", record["source"], reason, student_id, event_name))
    return athletes, issues


def check_record(record, athletes, events):
    """校验一条统一字段的成绩记录，返回 Result 或 Issue。

    依次检查学号格式、项目是否存在、成绩能否换算、该运动员是否报名了这个项目。
    不通过时返回 Issue("成绩异常", source, 原因, 学号, 项目)。

    提示：成绩换算用 parse_result_text()，它会抛出 ValueError，用 try/except 捕获。
    判断是否报名：athletes.get(学号) 存在，且项目编号 in athlete.event_ids。
    """
    student_id, event_name, raw, source = (
        record[key] for key in ("student_id", "event", "result", "source")
    )
    event = find_event(events, event_name)
    if not is_student_id(student_id):
        reason = "学号格式错误"
    elif event is None:
        reason = "项目不存在"
    elif not raw:
        reason = "成绩为空"
    else:
        try:
            value = parse_result_text(raw)
        except ValueError:
            reason = f"成绩格式错误：{raw}"
        else:
            athlete = athletes.get(student_id)
            if athlete and event.event_id in athlete.event_ids:
                return Result(student_id, event.event_id, value, source)
            reason = "未报名"
    return Issue("成绩异常", source, reason, student_id, event_name)


def import_results(records, athletes, events):
    """校验并整理成绩记录，返回 (有效成绩列表, 异常列表)。

    同一学号同一项目的记录：成绩相同视为重复，只保留先读到的一条；
    成绩不同视为冲突，该学号该项目的全部记录进入复核，不计入有效成绩。

    提示：先用 normalize_record() 统一字段，再交给 check_record()。
    用字典保存“(学号, 项目编号) → 已接受的成绩”，用集合保存已冲突的键。
    发现冲突时从结果列表中移除已有成绩，并把两条记录都记为「冲突」。
    """
    accepted, seen, conflicted, issues = {}, {}, set(), []
    for raw in records:
        record = normalize_record(raw)
        result = check_record(record, athletes, events)
        if isinstance(result, Issue):
            issues.append(result)
            continue
        key = (result.student_id, result.event_id)
        event = record["event"]
        reason = "同一学号同一项目存在不同成绩"
        if key in conflicted:
            issues.append(Issue("冲突", result.source, reason, result.student_id, event))
        elif key not in accepted:
            accepted[key] = result
            seen[key] = [(result, None)]
        elif result.value == accepted[key].value:
            index = len(issues)
            issues.append(Issue("重复", result.source, "与已有记录重复", result.student_id, event))
            seen[key].append((result, index))
        else:
            del accepted[key]
            conflicted.add(key)
            for previous, index in seen.pop(key):
                issue = Issue("冲突", previous.source, reason, previous.student_id, event)
                if index is None:
                    issues.append(issue)
                else:
                    issues[index] = issue
            issues.append(Issue("冲突", result.source, reason, result.student_id, event))
    return list(accepted.values()), issues


def apply_corrections(results, corrections, events):
    """按更正通知修改有效成绩，返回无法更正的异常列表。

    更正对象不存在或原成绩与当前成绩不一致时记录「更正异常」，且不修改成绩。
    修改成功后把来源改成“原来源（已更正）”。

    提示：在 results 中找到学号和项目都相同的那条成绩。
    原成绩和新成绩都用 parse_result_text() 换算。
    """
    indexed = {(row.student_id, row.event_id): row for row in results}
    issues = []
    for correction in corrections:
        student_id, event_name = correction["student_id"], correction["event"]
        event = find_event(events, event_name)
        row = indexed.get((student_id, event.event_id)) if event else None
        if row is None:
            reason = "更正对象不存在"
        else:
            try:
                old = parse_result_text(correction["old"])
                new = parse_result_text(correction["new"])
            except ValueError:
                reason = "更正成绩格式错误"
            else:
                if old == row.value:
                    row.value = new
                    if not row.source.endswith("（已更正）"):
                        row.source += "（已更正）"
                    continue
                reason = f"原成绩不符，当前成绩为 {row.value:.2f}"
        source = f"更正通知.txt 第 {correction['line']} 行"
        issues.append(Issue("更正异常", source, reason, student_id, event_name))
    return issues


def rank_event(results, event, points_rule):
    """对一个项目的有效成绩排名，返回带名次、积分和破纪录标记的明细行。

    径赛按成绩升序，田赛按成绩降序。成绩并列时名次相同，后面的名次顺延。
    每行包含学号、项目、成绩、名次、积分、破纪录和来源。

    提示：sorted(..., key=lambda result: result.value, reverse=event.sort_desc())。
    遍历时记录上一条成绩：与上一条不同才更新名次，名次等于当前序号。
    积分用 Event.points_for_rank()；破纪录用 event.get_record() 和 event.is_better()。
    """
    ordered = sorted(results, key=lambda row: row.value, reverse=event.sort_desc())
    rows, previous, rank = [], None, 0
    record = event.get_record()
    for index, result in enumerate(ordered, 1):
        if result.value != previous:
            rank = index
        rows.append({
            "学号": result.student_id, "项目": event.name, "成绩": result.value,
            "名次": rank, "积分": Event.points_for_rank(rank, points_rule),
            "破纪录": record is not None and event.is_better(result.value, record),
            "来源": result.source,
        })
        previous = result.value
    return rows


def rank_all(results, athletes, events, points_rule):
    """按项目编号依次排名，补充姓名和班级，返回全部明细行。"""
    rows = []
    for event_id in sorted(events):
        event_results = [result for result in results if result.event_id == event_id]
        for row in rank_event(event_results, events[event_id], points_rule):
            athlete = athletes[row["学号"]]
            rows.append({
                "学号": row["学号"],
                "姓名": athlete.name,
                "班级": athlete.class_name,
                **row,
            })
    return rows


def class_points(rows):
    """按班级累计积分和冠军数，返回按积分从高到低排列的字典列表。

    返回的每个字典包含班级、积分、冠军数三个键。

    提示：用字典按班级累计；名次等于 1 时冠军数加 1；
    最后用 sorted(..., key=lambda item: item["积分"], reverse=True)。
    """
    summary = {}
    for row in rows:
        name = row["班级"]
        item = summary.setdefault(name, {"班级": name, "积分": 0, "冠军数": 0})
        item["积分"] += row["积分"]
        item["冠军数"] += int(row["名次"] == 1)
    return sorted(summary.values(), key=lambda item: item["积分"], reverse=True)


def search_rows(rows, keyword):
    """按学号后缀或姓名片段查询明细行。关键字为空时返回空列表。

    提示：学号用 str.endswith() 比较，姓名用 in 判断；比较学号前统一转成大写。
    可以用列表推导式。
    """
    keyword = str(keyword).strip()
    if not keyword:
        return []
    return [
        row for row in rows
        if row["学号"].upper().endswith(keyword.upper()) or keyword in row["姓名"]
    ]
