"""English prose diagnostics and closed-question scoring. Pure standard library.
No learned model. Frozen literal aliases are supplied by the host.
"""
import argparse
from collections import defaultdict
import json
import re
from paper_check import digest, plain, require, read

VERSION = "0.3.0"
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
WORD = re.compile(r"[\w]+(?:[-’'/][\w]+|(?<=\d)[.,](?=\d)\d+)*%?")
BREAK = re.compile(r"""[.!?]+["'”’)\]]*\s+|\n\s*\n|\n(?=[ \t]*[-*•]\s)""")
ABBR = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Fig|Eq|Prof|vs|e\.g|i\.e|et al|U\.S)\.$",re.I)

def words(s):
    return [w.group().replace("’","'").casefold() for w in WORD.finditer(s)]

def sentences(blocks):
    """End positions and string offsets are exclusive. Keep block-local char offsets."""
    pos = 0
    for key, text in blocks.items():
        plain(key,"block id")
        plain(text,key)
        left = 0
        for m in [*BREAK.finditer(text), None]:
            right = len(text) if m is None else m.end()
            s = text[left:right]
            if m and ABBR.search(s.rstrip()) and "\n" not in m.group():
                continue
            start = left + len(s) - len(s.lstrip())
            left = right
            s = s.strip()
            w = words(s)
            if w:
                yield dict(block=key, char_start=start, char_end=start+len(s), text=s,
                           start=pos, end=pos+len(w), n=len(w), tokens=w)
                pos += len(w)

def analyze(draft, profile):
    require(isinstance(draft,dict) and draft, "Need prose block map")
    plain(profile["audience"],"audience")
    order = profile.get("order", list(draft))
    require(isinstance(order,list) and len(order)==len(set(order)) and set(order)==set(draft),
            "Specify each rendered block once")
    text = "".join(draft[k] for k in order if isinstance(draft[k],str))
    require(len(CJK.findall(text))<=0.05*max(1,len(text)),
            "English prose only: word and sentence rules do not fit Chinese, Japanese or Korean text")
    width = profile.get("window",40)
    require(type(width) is int and width>0,"Bad word window")
    rows = list(sentences({k:draft[k] for k in order}))
    require(rows,"No words found")
    aliases = defaultdict(dict)
    for term, names in profile.get("terms",{}).items():
        plain(term,"term")
        require(isinstance(names,list) and names,"Missing aliases "+term)
        for name in names:
            plain(name,term)
            key = tuple(words(name))
            require(key and aliases[key[0]].get(key,term)==term,"Empty or ambiguous alias "+name)
            aliases[key[0]][key] = term
    known = set(profile.get("known",[]))
    require(known <= set(profile.get("terms",{})), "Unknown prior term")
    seen = set(known)
    hits = defaultdict(list)
    first = []
    for i,row in enumerate(rows,1):
        row.update(sentence=i,new=[],mentions=[])
        w = row.pop("tokens")
        for j,token in enumerate(w):
            for key,term in aliases.get(token,{}).items():
                if tuple(w[j:j+len(key)]) != key:
                    continue
                a = row["start"]+j
                end = a+len(key)
                hits[term].append((a,end,i))
                if term not in row["mentions"]:
                    row["mentions"].append(term)
                if term not in seen:
                    seen.add(term)
                    first.append((a,term))
                    row["new"].append(term)
    total = rows[-1]["end"]
    # Peak count of distinct first mentions by their START within a word window.
    peak = []
    left = 0
    for j,(pos,_) in enumerate(first):
        while pos-first[left][0]>=width:
            left += 1
        if j-left+1>len(peak):
            peak = first[left:j+1]
    tasks = {}
    for name, ids in profile.get("tasks",{}).items():
        require(isinstance(ids,list) and ids and len(set(ids))==len(ids)
                and set(ids)<=set(profile["terms"]), "Invalid task "+name)
        missing = [x for x in ids if not hits[x]]
        if missing:
            tasks[name] = dict(missing=missing,ready_word=None,min_words=None)
            continue
        events = sorted((end,start,x) for x in ids for start,end,_ in hits[x])
        latest = {}
        ready = None
        best = None
        for end,start,x in events:
            latest[x] = max(start,latest.get(x,-1))
            if len(latest)==len(ids):
                if ready is None:
                    ready = end
                a = min(latest.values())
                if best is None or end-a<best[0]:
                    best = (end-a,a,end)
        tasks[name] = dict(missing=[],ready_word=ready,ready_pct=round(100*ready/total,2),
                           min_words=best[0],span_words_1based_inclusive=[best[1]+1,best[2]])
    deps = []
    for prereq,use in profile.get("prerequisites",[]):
        require({prereq,use}<=set(profile["terms"]), "Unknown prerequisite or use")
        if prereq in known or not hits[use]:
            continue
        start,_,i = hits[use][0]
        ends = [b for _,b,_ in hits[prereq]]
        if not ends or min(ends)>start:
            deps.append(dict(prerequisite=prereq,use=use,sentence=i,
                             wait_words=min(ends)-start if ends else None))
    return dict(version=VERSION,draft_hash=digest(draft),profile_hash=digest(profile),
                order_hash=digest(order),order=order,audience=profile["audience"],
                words=total,sentences=len(rows),longest=max(r["n"] for r in rows),
                new_terms=len(first),peak_sentence_new=max(len(r["new"]) for r in rows),
                window=width,peak_window_new=len(peak),peak_first_mentions=peak,
                tasks=tasks,late_or_absent=deps,locations=rows)

def compare(new, old, profile):
    """Score the old draft in its own order. A shared order would hide any reordering."""
    old_order = profile.get("baseline_order", list(old))
    base = analyze(old,{**profile,"order":old_order})
    now = analyze(new,profile)
    delta = {k:now[k]-base[k] for k in
             ["words","sentences","longest","new_terms","peak_sentence_new","peak_window_new"]}
    delta["tasks"] = {q:{k:round(t[k]-base["tasks"][q][k],2) for k in ("ready_word","ready_pct","min_words")}
                      if not t["missing"] and not base["tasks"][q]["missing"] else None
                      for q,t in now["tasks"].items()}
    return base,delta

def score(draft,key,run):
    """Use frozen categorical answers and approved support blocks. Never grade free prose."""
    require(run["kind"] in ("human","agent"),"Invalid reader kind")
    require(run["render_hash"]==digest(list(draft.items())),"Stale rendered order or text")
    require(run["key_hash"]==digest(key),"Stale task key")
    require(key and set(key)==set(run["answers"]), "Answer each task once, use null if unknown")
    marks = {}
    for q,g in key.items():
        plain(g["value"],q)
        require(g["support"] and set(g["support"])<=set(draft),"Bad evidence blocks")
        a = run["answers"][q]
        val = a["value"]
        if val is not None:
            plain(val,q)
        exact = val==g["value"]
        b = a.get("block")
        quote = a.get("quote","")
        located = bool(b in g["support"] and isinstance(quote,str)
                       and quote.strip() and quote in draft[b])
        marks[q] = dict(status="unknown" if val is None else "correct" if exact else "wrong",
                        quote_located=located)
    correct = sum(x["status"]=="correct" for x in marks.values())
    out = dict(kind=run["kind"],n=len(key),correct=correct,accuracy=correct/len(key),
               unknown=sum(x["status"]=="unknown" for x in marks.values()),
               correct_with_located_quote=sum(x["quote_located"] and x["status"]=="correct"
                                              for x in marks.values()),items=marks)
    fields = ["seconds","backtracks","effort"] if run["kind"]=="human" else ["input_tokens","output_tokens","tool_calls"]
    for k in fields:
        if k in run:
            v = run[k]
            require(type(v) is int and v>=0 and (k!="effort" or 1<=v<=9),"Bad "+k)
            out[k]=v
    return out

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft")
    parser.add_argument("profile")
    parser.add_argument("--baseline")
    parser.add_argument("--key")
    parser.add_argument("--run")
    args=parser.parse_args()
    try:
        d,p = read(args.draft),read(args.profile)
        result = analyze(d,p)
        result["render_hash"]=digest([(k,d[k]) for k in result["order"]])
        if args.baseline:
            result["baseline"],result["delta"]=compare(d,read(args.baseline),p)
        if args.key:
            key=read(args.key)
            result["key_hash"]=digest(key)
            if args.run:
                result["probe"]=score({k:d[k] for k in result["order"]},key,read(args.run))
        else:
            require(not args.run,"--run requires --key")
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as err:
        parser.error(str(err))
