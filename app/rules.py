"""Typed DSL evaluator and a conservative, extensible English compiler."""
import json, re, os, unicodedata, urllib.request
import copy, hashlib, threading
from concurrent.futures import ThreadPoolExecutor
from .prompt import SYSTEM_PROMPT

REASONS={"ACCOUNT_TAKEOVER","MULE_ACTIVITY","SOCIAL_ENGINEERING_SCAM","CARD_TESTING","DORMANT_REACTIVATION","NONE"}
DECISIONS={"APPROVE","HOLD","DECLINE"}
OPS={"eq","neq","gt","gte","lt","lte","in","not_in","contains_any","is_missing"}

def leaf(f,o,v=None):return {"fact":f,"op":o,"value":v}

def names(c):
    if "fact" in c:return {c["fact"]}
    if "not" in c:return names(c["not"])
    return set().union(*(names(x) for x in c.get("all",c.get("any",[]))))

def match(c, values):
    if "all" in c:return all(match(x,values) for x in c["all"])
    if "any" in c:return any(match(x,values) for x in c["any"])
    if "not" in c:return not match(c["not"],values)
    a,b,o=values.get(c["fact"]),c.get("value"),c["op"]
    if o=="is_missing":return a is None
    if a is None:return False
    if o in ("eq","neq"):
        return type(a) is type(b) and ((a==b) if o=="eq" else (a!=b))
    if o in ("gt","gte","lt","lte"):
        if type(a) is not int or type(b) is not int:return False
        return {"gt":a>b,"gte":a>=b,"lt":a<b,"lte":a<=b}[o]
    if o in ("in","not_in"):
        if not isinstance(b,list):return False
        found=any(type(a) is type(x) and a==x for x in b)
        return found if o=="in" else not found
    if o=="contains_any":
        norm=lambda s:unicodedata.normalize("NFC",s).lower()
        return isinstance(a,str) and isinstance(b,list) and any(isinstance(x,str) and norm(x) in norm(a) for x in b)
    return False

def validate(c, depth=0):
    if not isinstance(c,dict) or depth>8:raise ValueError("condition")
    if "fact" in c:
        if not isinstance(c["fact"],str) or c.get("op") not in OPS:raise ValueError("leaf")
        return
    if len(c)!=1:raise ValueError("group")
    k=next(iter(c))
    if k=="not":validate(c[k],depth+1)
    elif k in ("all","any") and isinstance(c[k],list):
        for x in c[k]:validate(x,depth+1)
    else:raise ValueError("group")

def outcome(text):
    # Mask quoted user data so memo words never become instructions.
    s=re.sub(r'"[^"]*"',"",text).lower().replace("’","'")
    m=re.search(r"\b(approve|hold|decline) it\b",s)
    if not m:raise ValueError("outcome")
    # Pick the reason named closest after the outcome verb; set order must not decide.
    found=[]
    for r in sorted(REASONS-{"NONE"}):
        x=re.search(r"\bas (?:an? )?"+r.lower().replace("_"," ")+r"\b",s[m.end():])
        if x:found.append((x.start(),r))
    reason=min(found)[1] if found else None
    if reason is None and "no fraud reason" in s:reason="NONE"
    if reason is None:raise ValueError("reason")
    if "don't check any further rules" in s:stop=True
    elif "keep checking the rest" in s:stop=False
    else:raise ValueError("stop")
    return {"decision":m.group(1).upper(),"reason":reason,"freeze":"freeze the account" in s},stop

def local_condition(text):
    # Conservative patterns; expand using synthetic paraphrases, not IDs.
    s=text.lower().replace("’","'")
    if "then " in s and s.startswith("if "):s=s[3:s.index("then ")]
    elif "when " in s:s=s.split("when ",1)[1].split(". once",1)[0]
    elif s.startswith("if "):
        s=re.split(r",\s*(?:approve|hold|decline) it",s[3:],maxsplit=1)[0]
    else:raise ValueError("condition placement")
    if ":" in s and "things" in s.split(":",1)[0]:s=s.split(":",1)[1]
    # Parenthetical event lists are descriptive, not logical grouping.
    s=re.sub(r"\([^()]*\)","",s).strip(" ,.")
    # "50,000 Taka" -> "50000 Taka"; only digit groups, so list commas are untouched.
    s=re.sub(r"(?<=\d),(?=\d{3}\b)","",s)
    s=re.sub(r",?\s+and on top of both of those\s+",", and ",s)
    def atom(p):
        p=p.strip(" ,.")
        if re.search(r"payee.*never paid before",p):
            if not re.search(r"\d",p):return leaf("counterparty.is_new","eq",True)
        m=re.search(r"(?:sim (?:was )?swapped|sim swap was)\s+(\d+) minutes ago or less",p)
        if m:return leaf("f.mins_since_sim_swap","lte",int(m[1]))
        m=re.search(r"failed to log in\s+(\d+)\s+or more times in the\s+(\d+) minutes",p)
        if m:
            # The keyword table names the 25-minute window f.failed_25m, not f.failed_logins_25m.
            name="f.failed_25m" if m[2]=="25" else f"f.failed_logins_{m[2]}m"
            return leaf(name,"gte",int(m[1]))
        m=re.search(r"(?:at least\s+(\d+)|(\d+)\s+or more)\s+outgoing payment.*?in the\s+(\d+)\s+minutes",p)
        if m:
            n=int(m[3]);return leaf("f.out_cnt_60m" if n==60 else f"f.out_count_{n}m","gte",int(m[1] or m[2]))
        m=re.fullmatch(r"(?:the )?amount is (?:at least (\d+)(?: taka)?|(\d+)(?: taka)? or more|more than (\d+)(?: taka)?|less than (\d+)(?: taka)?|(\d+)(?: taka)? or less|no more than (\d+)(?: taka)?|exactly (\d+)(?: taka)?)",p)
        if m:
            i=next(i for i,v in enumerate(m.groups()) if v is not None)
            return leaf("event.amount",["gte","gte","gt","lt","lte","lte","eq"][i],int(m.groups()[i]))
        if p in ("it's a transfer","it is a transfer","this is a transfer"):return leaf("event.type","eq","TRANSFER")
        if p in ("all of an empty list of conditions are met, which is always true","all of an empty list of conditions are met"):return {"all":[]}
        raise ValueError("unsupported English: "+p)
    # The published spoken nested 'either ... or ...' form.
    if "either " in s:
        prefix,tail=s.split("either ",1)
        parts=re.split(r"\s+or\s+(?=(?:the |this |it |an |a |their |customer|account))",tail,maxsplit=1)
        if len(parts)!=2:raise ValueError("either")
        group={"any":[atom(x) for x in parts]}
        prefix=prefix.strip(" ,")
        prefix=re.sub(r"(?:,?\s*and)$","",prefix).strip(" ,")
        if not prefix:return group
        return {"all":[*[atom(x) for x in re.split(r",\s*(?:and\s+)?|\s+and\s+",prefix) if x.strip()],group]}
    parts=re.split(r",\s*(?:and\s+)?|\s+and\s+",s)
    return {"all":[atom(x) for x in parts]} if len(parts)>1 else atom(s)

def llm_condition(text):
    # Optional OpenAI-compatible provider; disabled without an explicit key.
    key=os.getenv("RULE_LLM_API_KEY")
    if not key:raise ValueError("no configured compiler provider")
    base=os.getenv("RULE_LLM_BASE_URL","https://api.openai.com/v1").rstrip("/")
    model=os.getenv("RULE_LLM_MODEL","").strip()
    if not model:raise ValueError("RULE_LLM_MODEL is not set")
    data=json.dumps({"model":model,"messages":[{"role":"system","content":SYSTEM_PROMPT},{"role":"user","content":text}],"response_format":{"type":"json_object"},"temperature":0}).encode()
    req=urllib.request.Request(base+"/chat/completions",data=data,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=float(os.getenv("RULE_LLM_TIMEOUT","4"))) as r:
        return parse_answer(json.load(r)["choices"][0]["message"]["content"])

def parse_answer(content):
    """Read the model's JSON even if it is wrapped in a code fence or in {"when": ...}."""
    s=content.strip()
    s=re.sub(r"^```(?:json)?\s*|\s*```$","",s)
    obj=json.loads(s)
    if isinstance(obj,dict) and "when" in obj and not ({"fact","all","any","not"}&obj.keys()):
        obj=obj["when"]
    return obj

def normalize(c):
    """Repair small, unambiguous slips in LLM output before validation.

    'is one of X' must carry a list even for one element, and is_missing has no value.
    """
    if not isinstance(c,dict):return c
    if "fact" in c:
        c=dict(c)
        if c.get("op") in ("in","not_in","contains_any") and not isinstance(c.get("value"),list):
            c["value"]=[c.get("value")]
        if c.get("op")=="is_missing":c["value"]=None
        return c
    if "not" in c:return {"not":normalize(c["not"])}
    for k in ("all","any"):
        if k in c and isinstance(c[k],list):return {k:[normalize(x) for x in c[k]]}
    return c

_cache={};_cache_lock=threading.Lock()

def condition_for(text):
    """Local parser first; LLM answers are cached by the sha256 of the text."""
    try:return local_condition(text)
    except ValueError:pass
    key=hashlib.sha256(text.encode("utf-8")).hexdigest()
    with _cache_lock:hit=_cache.get(key)
    if hit is None:
        hit=normalize(llm_condition(text));validate(hit)
        with _cache_lock:_cache[key]=hit
    return copy.deepcopy(hit)

def compile_one(rule):
    text=rule["text"]
    then,stop=outcome(text)
    condition=condition_for(text)
    validate(condition)
    return {"id":rule["id"],"when":condition,"then":then,"stop":stop}

def compile_rules(rules):
    active=[r for r in sorted(rules["rules"],key=lambda r:(r["priority"],r["id"])) if r["enabled"]]
    if len(active)<2:return [compile_one(r) for r in active]
    # Rules that need the LLM are network-bound; compile them side by side so a
    # ruleset of several such rules still fits in the time budget. Order is kept.
    with ThreadPoolExecutor(max_workers=min(8,len(active))) as pool:
        return list(pool.map(compile_one,active))
