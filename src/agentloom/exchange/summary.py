"""The page the person reads before saying yes. Written by code from the records, not by a model."""

from __future__ import annotations

from typing import Any, Mapping

WORDS = {
    "en": {
        "push": "Push {name} to the {pack} pack of {upstream}", "pull": "Take in what is new upstream",
        "ready": "Passed every check. Your yes opens the pull request.",
        "undecided": "**Not settled.** Read the open points first; a yes publishes it anyway.",
        "p_ready": "Passed every check. Your yes puts it on a new branch.",
        "p_undecided": "**Not settled.** Read the open points first; a yes takes it in anyway.",
        "situation": "Situation", "cost": "Cost", "free": "steps without a model", "models": "Models",
        "files": "Files that become public", "new": "new", "changed": "changed", "open": "Open points",
        "changes": "What was left out or rewritten", "before": "Yours", "after": "Public", "left": "(left out)",
        "notes": "Remarks of the models that stop nothing", "full": "Full text", "p_files": "Files that change",
        "decide": "Decide yourself", "rules": "New rules and knowledge: accept each one separately",
        "changed_rules": "Rules that change: your yes to this page is the yes to them",
        "no_models": "No model looked at this: read the changes yourself.", "seen": "already reviewed earlier",
        "first": "first time", "full review": "full review", "unchanged": "unchanged", "repair": "repair"},
    "zh": {
        "push": "推上去：{name} → {upstream} 的 {pack} 包", "pull": "加回来：上游的新内容",
        "ready": "全部检查通过。你同意后才开 PR。", "undecided": "**没谈拢。** 先看未解决的问题；你同意的话仍会照这样公开。",
        "p_ready": "全部检查通过。你同意后才写进一个新分支。",
        "p_undecided": "**没谈拢。** 先看未解决的问题；你同意的话仍会照这样加进来。",
        "situation": "情况", "cost": "花费", "free": "步没用模型", "models": "模型",
        "files": "会公开的文件", "new": "新", "changed": "改动", "open": "未解决的问题",
        "changes": "去掉或改写了什么", "before": "我们的原文", "after": "公开版", "left": "（去掉）",
        "notes": "模型的其他意见（不影响通过）", "full": "全文在", "p_files": "会改动的文件",
        "decide": "要你来选", "rules": "新增的规则和知识：每条要你单独接受", "changed_rules": "改动的规则：你同意这一页，就算接受",
        "no_models": "这次没有模型看过，请自己读一遍改动。", "seen": "以前审过",
        "first": "第一次", "full review": "完整审查", "unchanged": "没有变化", "repair": "修复"}}


def _cell(text: str, limit: int = 160) -> str:
    flat = " ".join(text.split()).replace("|", "\\|")
    return flat if len(flat) <= limit else flat[:limit] + "…"


def _head(run: Any, w: Mapping[str, str], title: str, verdict: str, situation: str, roles: Mapping[str, str]) -> list[str]:
    name = {"en": "changed in part", "zh": "改了一部分"}["zh" if w is WORDS["zh"] else "en"]
    out = [f"# {title}", "", verdict, "",
           f"- {w['situation']}: {w.get(situation, situation) if situation != 'changed' else name}",
           f"- {w['cost']}: ${run.spent:.2f}, {run.steps_without_model}/{run.steps} {w['free']}"]
    if roles:
        out.append(f"- {w['models']}: " + ", ".join(f"{k} {v}" for k, v in roles.items()))
    return out


def _list(title: str, items: list[str]) -> list[str]:
    return ["", f"## {title}", "", *(f"- {x}" for x in items)] if items else []


def push_summary(push: Any, status: str, files: Mapping[str, str], still: list[str], notes: list[Any]) -> str:
    w = WORDS[push.config.language]
    title = w["push"].format(name=push.bundle.name, pack=push.bundle.pack, upstream=push.config.upstream)
    out = _head(push.run, w, title, w[status], push.situation, push.models.roles if push.run.model_calls else {})
    out += _list(w["open"], still)
    out += _list(w["files"], [f"`{p}` ({w['changed'] if (push.upstream / p).exists() else w['new']})" for p in files])
    rows = []
    for d in push.documents:
        for u in d.units:
            text = push.texts.get(u.id, u.text)
            if u.id in push.touched and text != u.text:
                rows.append(f"| {_cell(u.text)} | {_cell(text) if text else w['left']} |")
    if rows:
        out += ["", f"## {w['changes']}", "", f"| {w['before']} | {w['after']} |", "| --- | --- |", *rows]
    out += _list(w["notes"], [str(n) for n in notes] + push.notes)
    return "\n".join([*out, "", f"{w['full']}: `{push.run.dir / 'files'}`", ""])


def pull_summary(pull: Any, status: str, still: list[str]) -> str:
    w = WORDS[pull.config.language]
    out = _head(pull.run, w, w["pull"], w["p_" + status], pull.situation, pull.models.roles if pull.run.model_calls else {})
    if pull.unreviewed:
        out += ["", f"**{w['no_models']}**"]
    out += _list(w["open"], still)
    out += _list(w["decide"], pull.undecided_files)
    out += _list(w["changed_rules"], pull.changed_rules)
    out += _list(w["rules"], pull.rules)
    out += _list(w["p_files"], [f"`{c.path}` ({w['changed'] if c.before else w['new']}{', ' + w['seen'] if c.seen else ''})"
                                for c in pull.changes])
    out += _list(w["notes"], [str(n) for n in pull.notes])
    return "\n".join([*out, "", f"{w['full']}: `{pull.run.dir / 'changes.patch'}`", ""])
