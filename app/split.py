import json, threading
from concurrent.futures import ThreadPoolExecutor
from deepseek import ROOT, ask, prompt, read_json, write_json

progress = {"running": False, "message": ""}
lock = threading.Lock()

def L(x):
    return x if isinstance(x, list) else []

def empty():
    return {"book": {"title": "", "stats": ["力量", "敏捷", "智慧"], "opening": ""},
            "rules": [], "entities": [], "events": [], "pool": [], "templates": []}

def merge(data, part):
    for e in L(part.get("entities")):
        if not isinstance(e, dict) or not e.get("name"):
            continue
        old = next((x for x in data["entities"] if e.get("id") and x.get("id") == e["id"]), None) \
            or next((x for x in data["entities"] if x["name"] == e["name"]), None)
        if not old:
            data["entities"].append({**e, "id": f"e{len(data['entities'])+1}", "alias": L(e.get("alias"))})
            continue
        old["alias"] = list(dict.fromkeys(L(old.get("alias")) + L(e.get("alias"))))
        if e.get("secret"):
            old["secret"] = "；".join(filter(None, [old.get("secret"), str(e["secret"])]))
    for key in ("rules", "events", "pool", "templates"):
        data[key] += L(part.get(key))

def read_book(name):
    raw = (ROOT / "books" / name).read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030", errors="replace")

def run(name, limit):
    try:
        cfg = read_json(ROOT / "设置.json")
        size, workers = int(cfg["每段字数"]), max(1, int(cfg["同时拆几段"]))
        text = read_book(name)
        chunks = [text[i:i + size] for i in range(0, len(text), size)]
        if limit > 0:
            chunks = chunks[:limit]
        folder = ROOT / "data" / name[:-4]
        data = empty()
        for start in range(0, len(chunks), workers):
            progress["message"] = f"正在拆第 {start+1} 段起，共 {len(chunks)} 段"
            roster = "\n".join(f"{e['id']}|{'/'.join(map(str, [e['name']] + e['alias']))}|{e.get('brief','')}"
                               for e in data["entities"][-200:])

            def one(i):
                cache = folder / "拆书进度" / f"{size}_{i}.json"
                if cache.exists():
                    return read_json(cache)
                part = ask(prompt("拆书.txt"), f"花名册：\n{roster}\n\n原文：\n{chunks[i]}", 32000)
                write_json(cache, part)
                return part

            with ThreadPoolExecutor(workers) as pool:
                parts = list(pool.map(one, range(start, min(start + workers, len(chunks)))))
            for offset, part in enumerate(parts):
                if start + offset == 0 and isinstance(part.get("book"), dict):
                    data["book"].update({k: v for k, v in part["book"].items() if v})
                merge(data, part)
        progress["message"] = "正在合并重复人物"
        by_id = {e["id"]: e for e in data["entities"]}
        pairs = [[by_id[e["suspect"]], e] for e in data["entities"]
                 if e.get("suspect") in by_id and e["suspect"] != e["id"]]
        if pairs:
            same = L(ask('判断每组是否确定为同一个，没把握就不算。只输出 JSON：{"same":["后一张卡的编号"]}',
                         json.dumps(pairs, ensure_ascii=False)).get("same"))
            for old, new in pairs:
                if new["id"] in same and old in data["entities"]:
                    old["secret"] = "；".join(filter(None, [old.get("secret"), new["name"], new.get("secret")]))
                    data["entities"].remove(new)
        ev = data["events"]
        if len(ev) > 125:
            data["events"] = [ev[i * len(ev) // 125] for i in range(125)]
        write_json(folder / "资料.json", data)
        progress["message"] = f"拆完了：{len(data['entities'])} 个条目，{len(data['events'])} 个事件。点“开新游戏”。"
    except Exception as e:
        progress["message"] = f"拆书停下了：{e}。再点一次“拆书”会接着拆。"
    finally:
        progress["running"] = False

def start(name, limit):
    with lock:
        if progress["running"]:
            return
        progress.update(running=True, message="开始拆书")
    threading.Thread(target=run, args=(name, limit), daemon=True).start()
