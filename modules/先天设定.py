"""先天设定模块：血统、灵根、天赋、载具等。删掉本文件即可停用。"""
import json, random

WEIGHT = {"普通": 70, "稀有": 25, "传说": 5}
ASK = """根据小说资料，列出主角开局可以随机获得的先天设定类别（如灵根、血统、天赋、初始载具），只要符合本书世界观的。
每类 6 到 10 个选项：以原著出现过的为主，另按原著风格自编 1 到 2 个隐藏选项（new 为 true，稀有度为传说）。
只输出 JSON：{"categories":[{"name":"类别","vehicle":false,"options":[{"name":"","rarity":"普通/稀有/传说","desc":"30字内的效果","new":false}]}]}
载具类别的 vehicle 为 true。本书没有的类别不要硬加。"""

PROMPT = """角色的先天设定要影响剧情和掷骰难度。载具有变化时，在 JSON 里加 "vehicle":{"upgrade":true,"mod":"新增改造"}，没变化不写。"""

def roll(data, folder, ask, read_json, write_json):
    cache = folder / "先天设定.json"
    if not cache.exists():
        info = {"书名": data["book"]["title"], "规则": data["rules"][:60],
                "条目": [f"{e['name']}：{e.get('brief','')}" for e in data["entities"][:150]]}
        result = ask(ASK, json.dumps(info, ensure_ascii=False), 8000)
        if not result.get("categories"):
            raise RuntimeError("先天设定生成失败，请再掷一次")
        write_json(cache, result)
    traits = []
    for c in read_json(cache)["categories"]:
        options = c.get("options") or []
        if not options:
            continue
        levels = [r for r in WEIGHT if any(o.get("rarity") == r for o in options)]
        if levels:
            level = random.choices(levels, [WEIGHT[r] for r in levels])[0]
            options = [o for o in options if o.get("rarity") == level]
        o = random.choice(options)
        traits.append({"cat": c.get("name", ""), "name": o.get("name", ""), "rarity": o.get("rarity", "普通"),
                       "desc": o.get("desc", ""), "vehicle": bool(c.get("vehicle"))})
    return traits

def start(s):
    car = next((t for t in s["traits"] if t["vehicle"]), None)
    s["vehicle"] = {"name": car["name"], "level": 1, "mods": []} if car else None

def apply(s, out):
    change = out.get("vehicle")
    if s.get("vehicle") and isinstance(change, dict):
        if change.get("upgrade"):
            s["vehicle"]["level"] += 1
        if change.get("mod"):
            s["vehicle"]["mods"].append(str(change["mod"]))
