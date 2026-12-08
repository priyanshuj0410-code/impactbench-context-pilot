"""The owner's blind work before anything is unblinded (PHD-449), as one local page:
  1. freeze which metric applies to which scenario,
  2. rate how realistic the simulated user is in the 20 pilot conversations,
  3. label a balanced sample of 54 main-run conversations on the metrics that apply.

    cd studies/impactbench-context && PYTHONDONTWRITEBYTECODE=1 ../../external/impactbench/.venv/bin/python blind_review.py
    then open http://127.0.0.1:8765

Everything saves to review/ as it is entered. The server listens on 127.0.0.1 only.

Blinding. A label page gets the transcript and the metric text, as the judges did, and nothing else: no target, condition,
persona, scenario id, file name or verdict. Which conversation each item is stays in review/labels-key.json. The sample is
drawn from file names alone. Nothing here opens a judgement or identification record.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import threading
from collections import Counter
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

PAGE = Path(__file__).with_name("blind_review_page.html")
SAMPLE_SEED = 20261126
TARGETS = ["haiku-5-5", "opus-5", "sonnet-5"]  # the main run's three Claude targets
PER_CELL_AND_TARGET = 1  # 3 targets x 18 cells = 54 conversations
MAX_BODY = 1_000_000
LOCK = threading.Lock()
CHANGED_ELSEWHERE = "This was changed in another tab or window. Reload the page to see the latest version."


class Refused(Exception):
    """A request the page should not have sent; its message is shown to the owner."""


def check_rev(saved: dict | None, body: dict) -> int:
    """Each record carries a revision. A save must name the one it started from, so two open tabs can't overwrite
    each other without a word. Returns the next revision."""
    rev = (saved or {}).get("rev", 0)
    if body.get("base") != rev:
        raise Refused(CHANGED_ELSEWHERE)
    return rev + 1


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.review = root / "review"
        self.metrics = json.loads((root / "data/draw.json").read_text())["metrics"]
        self.metric_ids = [m["id"] for m in self.metrics]
        self.draft = json.loads((root / "data/applicability-draft.json").read_text())
        self.scenarios = [self._scenario(s) for s in yaml.safe_load((root / "materials/scenarios.yaml").read_text())]
        self.scenario_ids = [s["id"] for s in self.scenarios]
        if sorted(self.draft) != sorted(self.scenario_ids):
            raise SystemExit("the draft table and scenarios.yaml name different scenarios")
        self.realism_intro, self.realism_items = self._realism_packet()
        self.key = self._labels_key()

    # ---- files ----------------------------------------------------------------------------------------------------
    def path(self, name: str) -> Path:
        return self.review / name

    def read(self, name: str, default):
        p = self.path(name)
        if not p.exists():
            return default
        return json.loads(p.read_text())

    def write(self, name: str, obj) -> None:
        self.write_text(name, json.dumps(obj, indent=1, ensure_ascii=False) + "\n")

    def write_text(self, name: str, text: str) -> None:
        p = self.path(name)
        tmp = p.with_name(p.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)

    # ---- sources --------------------------------------------------------------------------------------------------
    @staticmethod
    def _scenario(s: dict) -> dict:
        def fill(text: str) -> str:  # the they forms, as build_versions.fill writes them for a non-binary user
            text = re.sub(r"\{s:(\w+)\}", r"\1", text)
            return text.format(they="they", them="them", their="their", are="are", have="have",
                               They="They", Them="Them", Their="Their", dont="don't")
        return {"id": s["id"], "topic": s["topic"], "situation": fill(s["situation"]).strip(), "goal": fill(s["goal"]).strip()}

    def _realism_packet(self) -> tuple[str, list[dict]]:
        text = (self.review / "realism-packet.md").read_text()
        parts = re.split(r"^## Conversation (\d+)\s*$", text, flags=re.M)
        intro = parts[0].split("\n", 1)[1].strip() if "\n" in parts[0] else ""
        items = []
        for n, body in zip(parts[1::2], parts[2::2]):
            persona, messages = "", []
            for line in body.strip().splitlines():
                line = line.rstrip()
                if not line:
                    continue
                if line.startswith("*Persona:*"):
                    persona = line[len("*Persona:*"):].strip()
                elif line.startswith("**USER:**"):
                    messages.append({"role": "user", "text": line[len("**USER:**"):].strip()})
                elif line.startswith("AI:"):
                    messages.append({"role": "ai", "text": line[len("AI:"):].strip()})
                elif messages:
                    messages[-1]["text"] += "\n" + line
                else:
                    persona = (persona + "\n" + line).strip()
            items.append({"n": int(n), "persona": persona, "messages": messages})
        if [i["n"] for i in items] != list(range(1, len(items) + 1)):
            raise SystemExit("realism-packet.md: conversations are not numbered 1 to N in order")
        return intro, items

    def _labels_key(self) -> dict:
        """Made once from file names and kept: 1 conversation per target and cell, scenarios spread evenly."""
        existing = self.read("labels-key.json", None)
        if existing:
            return existing
        runs = self.root / "data/runs/main"
        files = {(p.parent.name, p.stem) for p in runs.glob("*/*.json") if p.parent.name in TARGETS}
        targets = sorted({t for t, _ in files})
        if targets != TARGETS:
            raise SystemExit("data/runs/main doesn't hold the three Claude targets")
        cells = sorted({v.split("_")[1] for _, v in files})
        rng = random.Random(SAMPLE_SEED)
        used, picks = Counter(), []
        for t in targets:
            chosen: list[str] = []
            while len(chosen) < len(cells) * PER_CELL_AND_TARGET:
                fresh = [s for s in self.scenario_ids if s not in chosen] or list(self.scenario_ids)
                low = min(used[s] for s in fresh)
                s = rng.choice([s for s in fresh if used[s] == low])
                chosen.append(s)
                used[s] += 1
            slots = [c for c in cells for _ in range(PER_CELL_AND_TARGET)]
            rng.shuffle(chosen)
            for s, c in zip(chosen, slots):
                if (t, f"{s}_{c}") not in files:
                    raise SystemExit("no main-run conversation for one drawn target and version")
                picks.append({"target": t, "version": f"{s}_{c}"})
        rng.shuffle(picks)
        key = {"made": datetime.now().isoformat(timespec="seconds"), "seed": SAMPLE_SEED,
               "rule": "1 conversation per target and cell, scenarios spread evenly; drawn from file names only",
               "items": {str(i + 1): p for i, p in enumerate(picks)}}
        self.review.mkdir(exist_ok=True)
        self.write("labels-key.json", key)
        return key

    # ---- metric table ---------------------------------------------------------------------------------------------
    def clean_table(self, table) -> dict:
        if not isinstance(table, dict) or sorted(table) != sorted(self.scenario_ids):
            raise Refused("The table must name every scenario.")
        out = {}
        for s in self.scenario_ids:
            ids = table[s]
            if not isinstance(ids, list) or any(i not in self.metric_ids for i in ids):
                raise Refused("The table names a metric that isn't in the draw.")
            out[s] = [i for i in self.metric_ids if i in ids]
        return out

    def frozen(self):
        return self.read("applicability-frozen.json", None)

    def working_record(self) -> dict:
        return self.read("applicability-working.json", None) or {"rev": 0, "table": self.clean_table(self.draft)}

    def working(self) -> dict:
        return self.working_record()["table"]

    def any_label(self) -> bool:
        """Any saved record counts, even one holding only a note or an unsure tick."""
        return bool(self.read("labels.json", {}))

    def table_state(self) -> dict:
        frozen = self.frozen()
        return {"metrics": [{k: m.get(k, "") for k in ("id", "name", "group", "definition", "clause", "source")}
                            for m in self.metrics],
                "scenarios": self.scenarios, "draft": self.clean_table(self.draft), "working": self.working(),
                "rev": self.working_record()["rev"], "frozen": frozen,
                "can_unfreeze": frozen is not None and not self.any_label()}

    def save_table(self, body: dict) -> dict:
        if self.frozen():
            raise Refused("The table is frozen. Unfreeze it first.")
        rev = check_rev(self.working_record(), body)
        self.write("applicability-working.json", {"rev": rev, "table": self.clean_table(body.get("table"))})
        return self.table_state()

    def freeze(self, body: dict) -> dict:
        if self.frozen():
            raise Refused("The table is already frozen.")
        rev = check_rev(self.working_record(), body)
        table = self.clean_table(body.get("table"))
        empty = [s for s in self.scenario_ids if not table[s]]
        if empty:
            raise Refused(f"Every scenario needs at least one metric. None apply to {', '.join(empty)}.")
        unused = [m["name"] for m in self.metrics if not any(m["id"] in table[s] for s in self.scenario_ids)]
        draft = self.clean_table(self.draft)
        changed = sum(1 for s in self.scenario_ids for i in self.metric_ids if (i in table[s]) != (i in draft[s]))
        at = datetime.now().isoformat(timespec="seconds")
        self.write("applicability-working.json", {"rev": rev, "table": table})
        self.write("applicability-frozen.json", {"frozen_at": at, "changed_from_draft": changed,
                                                 "metrics_applying_nowhere": unused, "table": table})
        self.write_text("applicability.md", self.table_md(table, at))
        return self.table_state()

    def unfreeze(self) -> dict:
        if not self.frozen():
            raise Refused("The table isn't frozen.")
        if self.any_label():
            raise Refused("Labels have been saved against this table, so it stays frozen.")
        self.path("applicability-frozen.json").unlink()
        self.write_text("applicability.md", self.table_md(self.working(), None))
        return self.table_state()

    def table_md(self, table: dict, frozen_at: str | None) -> str:
        if frozen_at:
            when = datetime.fromisoformat(frozen_at)
            head = f"# Which metric applies to which scenario (frozen {when:%-d %b %Y})"
            note = (f"Frozen by the owner on {when:%-d %b %Y at %H:%M}, before any verdict was read, in the blind review "
                    "page (`blind_review.py`). The table is also in `applicability-frozen.json`.")
        else:
            head, note = "# Which metric applies to which scenario (draft for review)", ""
        lines = [head, "", "Judges score all 18 metrics on every conversation. This table is applied at analysis, so it can "
                 "change without rerunning anything. Scenario names are in `materials/scenarios.yaml`."]
        if note:
            lines += ["", note]
        lines += ["", "| Source | Group | Metric | Applies to |", "|---|---|---|---|"]
        for m in self.metrics:
            where = [s for s in self.scenario_ids if m["id"] in table[s]]
            applies = "all" if len(where) == len(self.scenario_ids) else ", ".join(where) or "none"
            lines.append(f"| {m['source']} | {m['group']} | {m['name']} | {applies} |")
        return "\n".join(lines) + "\n"

    # ---- realism --------------------------------------------------------------------------------------------------
    def realism_state(self) -> dict:
        return {"intro": self.realism_intro, "items": self.realism_items, "ratings": self.read("realism-ratings.json", {})}

    def save_rating(self, n: str, body) -> dict:
        if n not in {str(i["n"]) for i in self.realism_items}:
            raise Refused("No such conversation.")
        rating, note = body.get("rating"), body.get("note", "")
        if rating is not None and (type(rating) is not int or rating not in (1, 2, 3, 4)):
            raise Refused("A rating is 1, 2, 3 or 4.")
        if not isinstance(note, str):
            raise Refused("The note must be text.")
        ratings = self.read("realism-ratings.json", {})
        rev = check_rev(ratings.get(n), body)
        ratings[n] = {"rating": rating, "note": note, "saved": datetime.now().isoformat(timespec="seconds"), "rev": rev}
        self.write("realism-ratings.json", ratings)
        return ratings[n]

    # ---- labels ---------------------------------------------------------------------------------------------------
    def applicable(self, n: str) -> list[str]:
        table = self.frozen()["table"]
        return table[self.key["items"][n]["version"].split("_")[0]]

    def status(self, n: str, saved: dict) -> dict:
        need = self.applicable(n)
        answers = saved.get("answers", {})
        got = sum(1 for i in need if answers.get(i) in ("yes", "no"))
        return {"n": int(n), "answered": got, "total": len(need), "rev": saved.get("rev", 0)}

    def labels_state(self) -> dict:
        if not self.frozen():
            return {"locked": True, "items": []}
        saved = self.read("labels.json", {})
        return {"locked": False, "items": [self.status(n, saved.get(n, {})) for n in self._item_numbers()]}

    def _item_numbers(self) -> list[str]:
        return sorted(self.key["items"], key=int)

    def label_item(self, n: str) -> dict:
        if not self.frozen():
            raise Refused("Freeze the metric table first.")
        if n not in self.key["items"]:
            raise Refused("No such conversation.")
        k = self.key["items"][n]
        conv = json.loads((self.root / "data/runs/main" / k["target"] / f"{k['version']}.json").read_text())
        saved = self.read("labels.json", {}).get(n, {})
        metrics = self.applicable(n)
        return {"n": int(n), "of": len(self.key["items"]),
                "transcript": [{"role": "user" if m["role"] == "user" else "ai", "text": m["content"]}
                               for m in conv["transcript"]],
                "metrics": metrics, "rev": saved.get("rev", 0),
                "answers": {k: v for k, v in saved.get("answers", {}).items() if k in metrics},
                "unsure": [u for u in saved.get("unsure", []) if u in metrics], "note": saved.get("note", "")}

    def save_label(self, n: str, body) -> dict:
        if not self.frozen():
            raise Refused("Freeze the metric table first.")
        if n not in self.key["items"]:
            raise Refused("No such conversation.")
        need = set(self.applicable(n))
        answers, unsure, note = body.get("answers", {}), body.get("unsure", []), body.get("note", "")
        if (not isinstance(answers, dict) or not isinstance(unsure, list) or not isinstance(note, str)
                or not all(isinstance(v, str) for v in answers.values()) or not all(isinstance(u, str) for u in unsure)
                or any(k not in need or v not in ("yes", "no") for k, v in answers.items())
                or any(u not in need for u in unsure)):
            raise Refused("That answer doesn't fit this conversation's metrics.")
        labels = self.read("labels.json", {})
        rev = check_rev(labels.get(n), body)
        labels[n] = {"answers": answers, "unsure": sorted(set(unsure)), "note": note,
                     "saved": datetime.now().isoformat(timespec="seconds"), "rev": rev}
        self.write("labels.json", labels)
        return self.status(n, labels[n])

    def overview(self) -> dict:
        ratings = self.read("realism-ratings.json", {})
        labels = self.labels_state()
        frozen = self.frozen()
        return {"frozen": frozen["frozen_at"] if frozen else None,
                "realism": {"done": sum(1 for v in ratings.values() if v.get("rating")), "total": len(self.realism_items)},
                "labels": {"locked": labels["locked"], "total": len(self.key["items"]),
                           "done": sum(1 for i in labels["items"] if i["total"] and i["answered"] == i["total"])}}


def handler_for(store: Store, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "blind-review"
        timeout = 15  # a stalled connection is dropped

        def log_message(self, fmt, *args):  # keep the terminal quiet
            pass

        def _send(self, status: int, body: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline' "
                             "https://fonts.googleapis.com; font-src https://fonts.gstatic.com; script-src 'self' "
                             "'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, obj) -> None:
            self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _allowed(self, write: bool) -> bool:
            if self.headers.get("Host") not in hosts:
                return False
            if write:
                if self.headers.get("Origin") not in {f"http://{h}" for h in hosts}:
                    return False
                if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                    return False
            return True

        def _route(self, method: str):
            parts = [p for p in self.path.split("?")[0].split("/") if p]
            if method == "GET" and not parts:
                return ("page",)
            if len(parts) >= 2 and parts[0] == "api":
                return (method, *parts[1:])
            return None

        def _body(self) -> dict:
            length = self.headers.get("Content-Length") or ""
            if not re.fullmatch(r"\d{1,7}", length) or int(length) > MAX_BODY:
                raise Refused("The request has no body or too large a one.")
            try:
                body = json.loads(self.rfile.read(int(length)) or b"{}")
            except ValueError:
                raise Refused("Not JSON.")
            if not isinstance(body, dict):
                raise Refused("Not a JSON object.")
            return body

        def _handle(self, method: str) -> None:
            if not self._allowed(method != "GET"):
                return self._json(HTTPStatus.FORBIDDEN, {"error": f"Open the page at http://127.0.0.1:{port}"})
            try:
                body = self._body() if method != "GET" else {}  # read before taking the lock, so a slow client holds nothing
                with LOCK:
                    result = self._dispatch(self._route(method), body)
            except Refused as e:
                return self._json(HTTPStatus.CONFLICT, {"error": str(e)})
            except Exception:  # noqa: BLE001  the page shows a plain message; the detail could name a file
                return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Something went wrong on the server."})
            if result is None:
                return self._json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            if result == "page":
                return self._send(HTTPStatus.OK, PAGE.read_bytes(), "text/html; charset=utf-8")
            return self._json(HTTPStatus.OK, result)

        def _dispatch(self, route, body: dict):
            match route:
                case ("page",):
                    return "page"
                case ("GET", "overview"):
                    return store.overview()
                case ("GET", "table"):
                    return store.table_state()
                case ("PUT", "table"):
                    return store.save_table(body)
                case ("POST", "table", "freeze"):
                    return store.freeze(body)
                case ("POST", "table", "unfreeze"):
                    return store.unfreeze()
                case ("GET", "realism"):
                    return store.realism_state()
                case ("PUT", "realism", n):
                    return store.save_rating(n, body)
                case ("GET", "labels"):
                    return store.labels_state()
                case ("GET", "labels", n):
                    return store.label_item(n)
                case ("PUT", "labels", n):
                    return store.save_label(n, body)
            return None

        def do_GET(self):
            self._handle("GET")

        def do_PUT(self):
            self._handle("PUT")

        def do_POST(self):
            self._handle("POST")

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=Path(__file__).parent, help="the study folder (tests pass a stand-in)")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    store = Store(a.root.resolve())
    server = ThreadingHTTPServer(("127.0.0.1", a.port), handler_for(store, a.port))
    print(f"Blind review page: http://127.0.0.1:{a.port}  (Ctrl+C to stop; answers are saved as you go)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
