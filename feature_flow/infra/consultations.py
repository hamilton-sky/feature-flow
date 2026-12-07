"""Consultation records stored in the conductor checkpoint, across ticket and lane handoffs."""

import json


def entries(run):
    data = json.loads(run.get("consultations", "[]"))
    if not isinstance(data, list):
        raise ValueError("Invalid consultation history")
    for seq, item in enumerate(data, 1):
        if (not isinstance(item, dict) or set(item) != {
                    "id", "ticket", "lane", "from", "role", "question", "status", "checkout", "answer", "why"}
                or type(item["id"]) is not int or item["id"] != seq
                or not all(isinstance(item.get(key), str) for key in
                           ("ticket", "from", "role", "question", "status", "checkout", "answer", "why"))
                or item["from"] not in ("build", "review")
                or item["role"] not in ("architect", "po", "designer", "tester", "reviewer", "user")
                or type(item.get("lane")) is not int or item["lane"] < 0
                or item["status"] not in ("pending", "advised", "user_required", "user_answered", "reset")):
            raise ValueError("Invalid consultation record")
    return data


def open_question(ws, source, role, question, checkout):
    records = entries(ws.all)
    ident = len(records) + 1
    records.append({"id": ident, "ticket": ws.get("num"), "lane": ws.lane or 0,
                    "from": source, "role": role, "question": question[:8192],
                    "status": "pending", "checkout": checkout, "answer": "", "why": ""})
    ws.all["consultations"] = json.dumps(records, separators=(",", ":"))
    ws.st["consultation_id"] = str(ident)


def answered(ws, verdict, answer, why):
    ident = ws.get("consultation_id")
    if not ident:  # an ask started on an earlier version
        return
    records = entries(ws.all)
    record = records[int(ident) - 1]
    record.update(status={"given": "advised", "user": "user_required", "human": "user_answered"}[verdict],
                  answer=answer[:8192], why=why[:600])
    ws.all["consultations"] = json.dumps(records, separators=(",", ":"))

def after_reset(run):
    records = entries(run)
    for record in records:
        if record["status"] == "pending":
            record["status"] = "reset"
    return json.dumps(records, separators=(",", ":"))
