"""Known-good solutions that prove the coding checks can be passed."""

REFERENCE = {
"merge_intervals": '''
def merge_intervals(intervals):
    out = []
    for a, b in sorted(i for i in intervals if i[0] < i[1]):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out
''',
"parse_duration": '''
import re
def parse_duration(s):
    m = re.fullmatch(r"(?:([0-9]+)d)?(?:([0-9]+)h)?(?:([0-9]+)m)?(?:([0-9]+)s)?", s)
    if not s or not m:
        raise ValueError(s)
    return sum(int(g or 0) * k for g, k in zip(m.groups(), (86400, 3600, 60, 1)))
''',
"roman_to_int": '''
import re
def roman_to_int(s):
    if not s or not re.fullmatch("M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", s):
        return None
    v = [dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000)[c] for c in s]
    return sum(-a if a < b else a for a, b in zip(v, v[1:] + [0]))
''',
"make_cache": '''
from collections import OrderedDict
class Cache:
    def __init__(self, capacity, ttl):
        self.c, self.ttl, self.d = capacity, ttl, OrderedDict()
    def get(self, key, now):
        if key not in self.d or now - self.d[key][1] >= self.ttl:
            return None
        self.d.move_to_end(key)
        return self.d[key][0]
    def put(self, key, value, now):
        if key not in self.d and len(self.d) >= self.c:
            for k in [k for k, (_, t) in self.d.items() if now - t >= self.ttl]:
                del self.d[k]
            if len(self.d) >= self.c:
                self.d.popitem(last=False)
        self.d[key] = (value, now)
        self.d.move_to_end(key)
def make_cache(capacity, ttl):
    return Cache(capacity, ttl)
''',
"calculate": '''
import re
def calculate(expr):
    toks = re.findall(r"[0-9]+|[-+*/()]", expr) + ["$"]
    pos = 0
    def take():
        nonlocal pos
        pos += 1
        return toks[pos - 1]
    def factor():
        t = take()
        if t == "-":
            return -factor()
        if t == "(":
            v = add()
            take()
            return v
        return int(t)
    def mul():
        v = factor()
        while toks[pos] in "*/":
            op, w = take(), factor()
            if op == "*":
                v *= w
            else:
                q = abs(v) // abs(w)
                v = q if (v < 0) == (w < 0) else -q
        return v
    def add():
        v = mul()
        while toks[pos] in "+-":
            op, w = take(), mul()
            v = v + w if op == "+" else v - w
        return v
    return add()
''',
"order_tasks": '''
import heapq
def order_tasks(tasks, deps):
    need = {t: 0 for t in tasks}
    after = {t: [] for t in tasks}
    for a, b in set(deps):
        need[b] += 1
        after[a].append(b)
    heap = sorted(t for t in tasks if not need[t])
    out = []
    while heap:
        t = heapq.heappop(heap)
        out.append(t)
        for u in after[t]:
            need[u] -= 1
            if not need[u]:
                heapq.heappush(heap, u)
    return out if len(out) == len(tasks) else None
''',
"split_csv_line": '''
def split_csv_line(line):
    out, i = [], 0
    while True:
        if line[i:i + 1] == '"':
            buf, i = "", i + 1
            while True:
                j = line.find('"', i)
                if j < 0:
                    raise ValueError("unterminated")
                buf += line[i:j]
                if line[j + 1:j + 2] == '"':
                    buf, i = buf + '"', j + 2
                else:
                    i = j + 1
                    break
            if line[i:i + 1] not in ("", ","):
                raise ValueError("text after quote")
            out.append(buf)
        else:
            j = line.find(",", i)
            j = len(line) if j < 0 else j
            out.append(line[i:j])
            i = j
        if i >= len(line):
            return out
        i += 1
''',
"compare_versions": '''
def compare_versions(a, b):
    def key(v):
        core, _, pre = v.partition("+")[0].partition("-")
        ids = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")]
        return [int(x) for x in core.split(".")], (not pre), ids
    x, y = key(a), key(b)
    return (x > y) - (x < y)
''',
"add_months": '''
import calendar, datetime
def add_months(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    last = calendar.monthrange(y, m + 1)[1]
    end = d.day == calendar.monthrange(d.year, d.month)[1]
    return datetime.date(y, m + 1, last if end else min(d.day, last))
''',
"min_window": '''
from collections import Counter
def min_window(s, t):
    if not t:
        return ""
    need, missing, best, i = Counter(t), len(t), None, 0
    for j, c in enumerate(s):
        missing -= need[c] > 0
        need[c] -= 1
        while not missing:
            if best is None or j - i < best[1] - best[0]:
                best = (i, j)
            need[s[i]] += 1
            missing += need[s[i]] > 0
            i += 1
    return s[best[0]:best[1] + 1] if best else ""
''',
"glob_match": '''
def glob_match(pattern, s):
    toks, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\\\":
            toks.append(("lit", pattern[i + 1])); i += 2
        elif c == "[":
            j = pattern.index("]", i + 2)
            toks.append(("set", pattern[i + 1:j])); i = j + 1
        else:
            toks.append((c, "") if c in "*?" else ("lit", c)); i += 1
    def one(tok, ch):
        kind, v = tok
        if kind != "set":
            return kind == "?" or v == ch
        neg, v, k, hit = v[0] == "!", v.lstrip("!"), 0, False
        while k < len(v):
            if v[k + 1:k + 2] == "-" and k + 2 < len(v):
                hit |= v[k] <= ch <= v[k + 2]; k += 3
            else:
                hit |= v[k] == ch; k += 1
        return hit != neg
    row = [True] + [False] * len(s)
    for tok in toks:
        if tok[0] == "*":
            for k in range(1, len(row)):
                row[k] = row[k] or row[k - 1]
        else:
            row = [False] + [row[k] and one(tok, s[k]) for k in range(len(s))]
    return row[-1]
''',
"wrap_text": '''
def wrap_text(text, width):
    lines = []
    for w in text.split():
        if lines and len(w) <= width and len(lines[-1]) + 1 + len(w) <= width:
            lines[-1] += " " + w
        else:
            lines += [w[i:i + width] for i in range(0, len(w), width)]
    return lines
''',
"run_length": '''
from itertools import groupby
def run_length(s):
    return [(k, len(list(g))) for k, g in groupby(s)]
''',
}
