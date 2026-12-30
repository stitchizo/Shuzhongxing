import importlib.util, json, random, time
from deepseek import ROOT, ask, prompt, read_json, write_json
from split import L, empty, merge

def paths(name):
    folder = ROOT / "data" / name
    return folder / "资料.json", folder / "存档" / "save.json"

def plugins():
    found = []
    for f in sorted((ROOT / "modules").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f.stem, f)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        found.append(m)
    return found

def load_fixed(name):
    data = {**empty(), **read_json(paths(name)[0])}
    for f in sorted((ROOT / "modules").glob("*.json")):
        merge(data, read_json(f))
    return data

def view(name, s, data=None):
    data = data or load_fixed(name)
    nxt = next((i for i in range(len(data["events"])) if str(i) not in s["done"]), None)
    stage = "原著之后" if nxt is None else f"母{nxt//25+1}-子{nxt//5%5+1}-小{nxt%5+1}"
    keys = ("turn", "place", "rep", "stats", "items", "skills", "facts", "story",
            "name", "level", "xp", "hp", "mp", "san", "max", "traits", "vehicle")
    return {**{k: s[k] for k in keys}, "stage": stage, "title": data["book"]["title"] or name}

pending = {}

def roll(name):
    data = load_fixed(name)
    stats = {k: random.randint(3, 8) for k in data["book"]["stats"]}
    pending[name] = {"stats": stats, "max": {"hp": random.randint(80, 120), "mp": random.randint(30, 60),
                                            "san": random.randint(60, 100)}, "traits": []}
    for m in plugins():
        if hasattr(m, "roll"):
            pending[name]["traits"] += m.roll(data, paths(name)[0].parent, ask, read_json, write_json)
    return pending[name]

def upgrade(s):
    s.setdefault("name", "无名旅人")
    s.setdefault("traits", [])
    s.setdefault("vehicle", None)
    s.setdefault("level", 1)
    s.setdefault("xp", 0)
    s.setdefault("max", {"hp": 100, "mp": 40, "san": 80})
    for k in ("hp", "mp", "san"):
        s.setdefault(k, s["max"][k])

def start(name, player):
    if not player or name not in pending:
        raise RuntimeError("请先取名并掷属性")
    data = load_fixed(name)
    save = paths(name)[1]
    s = {"turn": 0, "place": "", "rep": 0, "name": player, "stats": dict(pending[name]["stats"]), "max": dict(pending[name]["max"]),
         "items": [], "skills": [], "facts": [], "story": [], "done": {}, "notes": [], "npcs": [],
         "cool": 2, "miss": 0, "wait": 0}
    upgrade(s)
    s["traits"] = list(pending[name]["traits"])
    for m in plugins():
        if hasattr(m, "start"):
            m.start(s)
    play(data, s, "开始游戏，描述开局。开局处境：" + str(data["book"]["opening"]), opening=True)
    if save.exists():
        save.replace(save.with_name(f"旧存档{int(time.time())}.json"))
    write_json(save, s)
    return view(name, s, data)

def act(name, text):
    data = load_fixed(name)
    s = read_json(paths(name)[1])
    upgrade(s)
    if text:
        play(data, s, text)
        write_json(paths(name)[1], s)
    return view(name, s, data)

def play(data, s, text, opening=False):
    recent = "\n".join(f"玩家：{t['me']}\n结果：{t['text']}" for t in s["story"][-3:])
    events = [(i, e) for i, e in enumerate(data["events"]) if str(i) not in s["done"]][:3]
    hay = text + s["place"] + recent[-800:] + json.dumps(events, ensure_ascii=False)
    cards = [f"{e['name']}({e.get('type','')})：{e.get('brief','')}" for e in data["entities"]
             if any(n and str(n) in hay for n in [e["name"]] + L(e.get("alias")))][:12]
    notes = [n for n in s["notes"] if n.get("used", 0) < 2 and
             ((n.get("place") and n["place"] == s["place"]) or any(str(w) in hay for w in L(n.get("who"))))][-4:]
    for n in notes:
        n["used"] = n.get("used", 0) + 1
    shown = [{"n": i, **{k: v for k, v in e.items() if k != "else"}} for i, e in events]
    msg = [f"近期剧情：\n{recent}", "相关条目：\n" + "\n".join(cards),
           "原著事件（条件都成立才发生）：" + json.dumps(shown, ensure_ascii=False),
           "事实：" + "；".join(map(str, s["facts"][-30:])),
           "玩家过往（可让人顺口提一句）：" + json.dumps(notes, ensure_ascii=False),
           "已有新角色：" + json.dumps(s["npcs"][-8:], ensure_ascii=False),
           "玩家：" + json.dumps({k: s[k] for k in ("name", "stats", "hp", "mp", "san", "max", "level", "items", "skills", "rep", "place", "traits", "vehicle")}, ensure_ascii=False)]
    if events and s["wait"] >= 4:
        msg.append(f"事件 {events[0][0]} 该有结果了。")
    hit = None
    if not opening:
        if s["cool"] > 0:
            s["cool"] -= 1
        elif data["pool"] and (random.randint(1, 6) == 1 or s["miss"] >= 7):
            near = [p for p in data["pool"] if p.get("place") and p["place"] in s["place"]]
            hit = random.choice(near or data["pool"])
            msg.append(f"本回合插入突发事件：{hit.get('text')}。打断玩家，停在需要应对处。"
                       f"造新怪物和道具时参考：{'；'.join(map(str, data['templates'][:5]))}")
    msg = "\n".join(msg + ["本回合行动：" + text])
    hero = str(data["book"].get("hero") or "")
    rules = "；".join(map(str, data["rules"][:12]))
    if hero:
        msg, rules = msg.replace(hero, s["name"]), rules.replace(hero, s["name"])
    system = prompt("主持.txt") + f"\n书名：{data['book']['title']}\n常驻规则：" + rules
    system += f"\n玩家叫{s['name']}，就是本书主角，取代原著主角{hero}的位置；原著主角不再另外出现。"
    mods = plugins()
    system += "".join("\n" + getattr(m, "PROMPT", "") for m in mods)
    out, roll_text, xp = ask(system, msg), "", 0
    if out.get("check"):
        c = out["check"]
        chance = max(5, min(95, 50 + int(s["stats"].get(c.get("stat"), 5) - int(c.get("diff", 5))) * 10))
        ok = random.randint(1, 100) <= chance
        xp = 20 if ok else 10
        roll_text = f"掷骰：{c.get('stat')}，成功率 {chance}%，{'成功' if ok else '失败'}"
        out = ask(system, msg + f"\n掷骰结果：{'成功' if ok else '失败'}。直接写剧情。")
    if not out.get("text"):
        raise RuntimeError("模型没有给出剧情，请再试一次")
    if hit:
        s["cool"], s["miss"] = 2, 0
        xp += 10
    elif not opening and s["cool"] == 0:
        s["miss"] += 1
    s["turn"] += 1
    s["wait"] += 1
    s["place"] = str(out.get("place") or s["place"])
    s["rep"] += int(out.get("rep") or 0)
    for key in ("facts", "items", "skills"):
        s[key] += [str(x) for x in L(out.get(key))]
    s["npcs"] += L(out.get("npcs"))
    for k, v in (out.get("statUp") or {}).items():
        if k in s["stats"]:
            s["stats"][k] += max(-1, min(1, int(v)))
    if isinstance(out.get("note"), dict) and out["note"].get("do"):
        s["notes"].append({**out["note"], "used": 0})
    for field, label in (("happened", "发生"), ("broken", "落空")):
        for n in L(out.get(field)):
            if any(i == n for i, _ in events) and str(n) not in s["done"]:
                e = data["events"][n]
                s["done"][str(n)] = label
                s["facts"].append(str(e.get("else")) if label == "落空" else f"{e.get('who')}{e.get('do')}")
                s["wait"] = 0
                xp += 15 if label == "发生" else 0
    for k in ("hp", "mp", "san"):
        delta = max(-40, min(40, int(out.get(k) or 0)))
        s[k] = max(0, min(s["max"][k], s[k] + delta))
    notice = []
    for k, fact in (("hp", "重伤昏迷，付出了代价"), ("san", "理智崩溃，做出了失控的事")):
        if s[k] == 0:
            s[k] = s["max"][k] // 4
            s["facts"].append(s["name"] + fact)
            notice.append(fact)
    for m in mods:
        if hasattr(m, "apply"):
            m.apply(s, out)
    s["xp"] += xp
    while s["xp"] >= 100 * s["level"]:
        s["xp"] -= 100 * s["level"]
        s["level"] += 1
        s["max"]["hp"] += 10
        s["max"]["mp"] += 5
        for k in ("hp", "mp", "san"):
            s[k] = s["max"][k]
        up = random.choice(list(s["stats"]))
        s["stats"][up] += 1
        notice.append(f"升到 {s['level']} 级，{up}+1")
    roll_text = "　".join(filter(None, [roll_text] + notice))
    s["story"].append({"me": "" if opening else text, "text": out["text"], "roll": roll_text})
