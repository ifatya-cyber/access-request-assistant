"""Local Knowledge Base: markdown policy docs with front matter + an embedded ```json rules block."""
import glob
import json
import os
import re

_TOKEN = re.compile(r"[a-z0-9_\-\u0590-\u05ff]+")


class KnowledgeBase:
    def __init__(self, folder):
        self.docs = [self._parse(p) for p in sorted(glob.glob(os.path.join(folder, "*.md")))]

    @staticmethod
    def _parse(path):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        meta, body = {}, text
        m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
        if m:
            for line in m.group(1).splitlines():
                k, _, v = line.partition(":")
                meta[k.strip()] = v.strip()
            body = m.group(2)
        rules = {}
        r = re.search(r"```json\n(.*?)```", body, re.S)
        if r:
            rules = json.loads(r.group(1))
        return {"source_id": meta.get("id", os.path.basename(path)), "title": meta.get("title", ""),
                "applies_to": [x.strip() for x in meta.get("applies_to", "").split(",") if x.strip()],
                "file": os.path.basename(path), "body": body, "rules": rules}

    def catalog(self):
        """{system: [roles]} derived from the policy docs."""
        cat = {}
        for d in self.docs:
            for s in d["applies_to"]:
                if s != "*" and "roles" in d["rules"]:
                    cat.setdefault(s, []).extend(d["rules"]["roles"].keys())
        return cat

    def search(self, query, top_k=3):
        q = set(_TOKEN.findall(query.lower()))
        hits = []
        for d in self.docs:
            words = _TOKEN.findall((d["title"] + " " + d["body"]).lower())
            score = sum(min(words.count(t), 3) for t in q)
            if q & set(d["applies_to"]):
                score += 10
            if q & set(d["rules"].get("roles", {})):
                score += 8  # the policy that defines the requested role
            if "*" in d["applies_to"]:
                score += 4
            if score > 0:
                line = next((ln.strip() for ln in d["body"].splitlines()
                             if ln.strip() and not ln.startswith(("#", "`", "{", "}", " ", "|")) and q & set(_TOKEN.findall(ln.lower()))), "")
                hits.append({"source_id": d["source_id"], "title": d["title"], "score": score,
                             "file": d["file"], "applies_to": d["applies_to"],
                             "snippet": line[:180], "rules": d["rules"]})
        hits.sort(key=lambda h: -h["score"])
        return {"results": hits[:top_k]}
