"""Offline writing-check prototype. Python 3.10+. English prose, stable block IDs.
A candidate is a JSON object {block_id: text}. The read-only specification comes
from the orchestrator. A preflight pass never authorizes publication.
"""
import argparse, hashlib, json, re, sys
from difflib import SequenceMatcher
from pathlib import Path

def require(condition, msg):
    if not condition:
        raise ValueError(msg)

def plain(obj, label):
    require(isinstance(obj,str) and obj.strip(), 'Missing text: '+label)

def digest(obj):
    data=json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    return hashlib.sha256(data.encode()).hexdigest()

def order_digest(draft):
    """digest() sorts keys, so it cannot see a reordered paper. This one can."""
    return digest(list(draft))

UNSTATED=re.compile(r'(?:not stated(?: here)?|unknown|unclear|none|n/?a)\W*',re.I)

def sentences(s):
    return [x for x in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9“"])',s.strip()) if x]

def signals(s):
    split=sentences(s)
    return dict(words=len(s.split()),sentences=len(split),max_sentence=max((len(x.split()) for x in split),default=0),
                digit_tokens=sum(bool(re.search(r'\d',w)) for w in s.split()))

def normalized(s):
    return ' '.join(s.split())

def tokens(s):
    return re.findall(r"[a-z0-9]+(?:[-’'][a-z0-9]+)*",s.lower())

def check(spec, draft):
    blocks=spec['blocks']
    require(isinstance(blocks,dict) and blocks and isinstance(draft,dict), 'Need nonempty blocks and draft mapping')
    for key in ('audience','mode','writer_id','source_version'):
        plain(spec[key],key)
    report=dict(draft_hash=digest(draft),order_hash=order_digest(draft),spec_hash=digest(spec),errors=[],notes=[],metrics={})
    def add(hard, key, code, evidence):
        report['errors' if hard else 'notes'].append(dict(block=key,code=code,evidence=evidence))
    # Opt-in. Bind visible order via spec_hash without changing older reviews.
    if "reader_profile" in spec:
        require(isinstance(spec["reader_profile"],dict),"Need reader_profile object")
        require(spec["reader_profile"].get("audience")==spec["audience"],"Audience mismatch")
        require(spec["reader_profile"].get("order")==list(draft),"Rendered order changed")
    for k in sorted(set(draft)-set(blocks)):
        add(True,k,'UNPLANNED_BLOCK',k)
    for k,block in blocks.items():
        plain(k,'id')
        for fld in ('job','source','boundary'):
            plain(block[fld], k+'/'+fld)
        text=draft.get(k)
        if not isinstance(text,str) or not text.strip():
            add(True,k,'MISSING_BLOCK',k)
            continue
        s=normalized(text)
        report['metrics'][k]=signals(s)
        for field in ('required','forbidden'):
            items=block.get(field,[])
            require(isinstance(items,list),'Expected list for '+field)
            for literal in items:
                plain(literal,k+'/'+field)
                # Match complete numeric expressions, e.g. 1/5 does not match 11/5.
                pat=r'(?<![\w/])(?<!\d[.,])'+re.escape(normalized(literal))+r'(?![\w/%]|[.,]\d)'
                found=re.search(pat,s,re.I) is not None
                if found != (field=='required'):
                    add(True,k,'LOCK_'+field.upper(),literal)
        if spec['mode']=='submission' and re.search(r'\b(?:TODO|TBD|PLACEHOLDER|FIXME)\b|\bto be inserted\b|\?\?',s,re.I):
            add(True,k,'PLACEHOLDER',s[:120])
        for sent in sentences(s):
            if len(sent.split())>spec.get('long_sentence',38):
                add(False,k,'LONG_SENTENCE',sent)
            if signals(sent)['digit_tokens']>=5:
                add(False,k,'NUMBER_CLUSTER',sent)
            if re.search(r'\b(?:proves?|always|never|guarantee[sd]?|all cases|universally|best|only|every)\b',sent,re.I):
                add(False,k,'CHECK_SCOPE',sent)
            if re.search(r'\b(?:executed|deployed|in production|saved|reduces? costs?)\b',sent,re.I):
                add(False,k,'CHECK_STAGE_OR_COST',sent)
        labels=sorted(set(re.findall(r'\b[A-Z]{2,}[a-z]?\d*\b|\b(?:Tier|Layer|Gate|Pool|Loop) [A-Z0-9]\b',s)))
        if len(labels)>=4:
            add(False,k,'LABEL_CLUSTER',labels)
    if all(isinstance(draft.get(k),str) for k in ('abstract','intro')):
        a,b=map(lambda k:tokens(draft[k]),('abstract','intro'))
        m=SequenceMatcher(None,a,b,autojunk=False).find_longest_match(0,len(a),0,len(b))
        if m.size>=spec.get('overlap_words',9):
            add(False,'abstract+intro','REPEATED_SPAN',' '.join(a[m.a:m.a+m.size]))
    if not report['errors'] and 'reader_profile' in spec:
        from reader_load import analyze
        report['reader_diagnostics']=analyze(draft,spec['reader_profile'])
    report['state']='REVISE' if report['errors'] else 'AWAIT_INDEPENDENT_REVIEW'
    return report

def evaluate(spec,draft,review=None):
    out=check(spec,draft)
    if out['errors'] or review is None:
        return out
    # A review written before v0.3 has no order_hash or blind record, so it is stale too.
    blind=review.get('blind') or {}
    stale=[k for k in ('draft_hash','order_hash','spec_hash') if review.get(k)!=out[k]]
    stale+=['blind.'+k for k in ('draft_hash','order_hash') if blind.get(k)!=out[k]]
    if stale:
        out.update(state='STALE_REVIEW',stale=stale)
        return out
    plain(review['reviewer_id'],'reviewer_id')
    require(review['reviewer_id'].strip().casefold()!=spec['writer_id'].strip().casefold(),'Writer cannot review self')
    plain(blind['reviewer_id'],'blind/reviewer_id')
    require(blind['reviewer_id'].strip().casefold()!=spec['writer_id'].strip().casefold(),'Writer cannot be the blind reader')
    fields=('problem','consequence','decision','limit')
    for field in fields:
        plain(review['retelling'][field],field)
    require(isinstance(review['retelling'].get('first_guess'),str),'Record first_guess, use "" if the reader never guessed')
    gaps=[f for f in fields if UNSTATED.fullmatch(review['retelling'][f].strip())]
    require(len(gaps)<len(fields),'Blind read recovered nothing, run it again')
    checks=review['checks']
    require(isinstance(checks,dict) and set(checks)==set(spec['blocks']),'Review every block exactly once')
    verdicts=set()
    for k,c in checks.items():
        for field in ('quote','reason','verdict'): plain(c[field],k+'/'+field)
        require(normalized(c['quote']) in normalized(draft[k]), 'Unanchored review quote: '+k)
        require(c['verdict'] in ('ok','revise','human'), 'Unknown verdict')
        if c['verdict']!='ok': plain(c['action'],k+'/action')
        verdicts.add(c['verdict'])
    # The evidence pass cannot approve a paper whose reader missed the problem or the decision.
    lost=[f for f in gaps if f in ('problem','decision')]
    if lost:
        out['notes'].append(dict(block='*',code='BLIND_READER_MISSED',evidence=lost))
    out['state']='NEEDS_AUTHOR' if 'human' in verdicts else 'REVISE' if 'revise' in verdicts else 'NEEDS_AUTHOR' if lost else 'READY_FOR_AUTHOR'
    return out

def read(path):
    def unique(items):
        obj={}
        for k,v in items:
            require(k not in obj,'Duplicate key: '+k)
            obj[k]=v
        return obj
    return json.loads(Path(path).read_text(encoding='utf-8'),object_pairs_hook=unique)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec')
    parser.add_argument('draft')
    parser.add_argument('--review')
    args=parser.parse_args()
    try:
        report=evaluate(read(args.spec),read(args.draft),read(args.review) if args.review else None)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        sys.exit({'READY_FOR_AUTHOR':0,'AWAIT_INDEPENDENT_REVIEW':10,'REVISE':20,'NEEDS_AUTHOR':30,'STALE_REVIEW':40}[report['state']])
    except (OSError,KeyError,ValueError,TypeError,AttributeError) as ex:
        print(json.dumps({'state':'INVALID_INPUT','message':str(ex)},ensure_ascii=False))
        sys.exit(50)
