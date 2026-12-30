import json, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)

def prompt(name):
    return (ROOT / "prompts" / name).read_text(encoding="utf-8-sig")

def ask(system, user, max_tokens=8000):
    cfg = read_json(ROOT / "设置.json")
    key = cfg["api_key"].strip()
    if not key.isascii() or not key:
        raise RuntimeError("还没在 设置.json 里填密钥")
    body = {"model": cfg["model"], "thinking": {"type": "disabled"}, "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request("https://api.deepseek.com/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    error = ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                choice = json.load(r)["choices"][0]
            if choice["finish_reason"] == "length":
                raise RuntimeError("回答被截断，请把 设置.json 里的每段字数调小")
            return json.loads(choice["message"]["content"])
        except urllib.error.HTTPError as e:
            error = f"接口返回 {e.code}"
            if e.code in (400, 401, 402):
                break
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            error = f"网络或返回内容有问题：{e}"
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(error)
