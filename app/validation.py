"""Request shape and domain validation. Unknown extra keys are tolerated."""
from datetime import datetime,date
import re

class Invalid(Exception):
    def __init__(self,code,status=400):self.code,self.status=code,status

def field(obj,k,typ,nullable=False):
    if not isinstance(obj,dict):raise Invalid("INVALID_FIELD")
    if k not in obj or (obj[k] is None and not nullable):raise Invalid("MISSING_FIELD")
    v=obj[k]
    if v is None and nullable:return v
    if type(v) is not typ:raise Invalid("INVALID_FIELD")
    return v

def enum(obj,k,values):
    if field(obj,k,str) not in values:raise Invalid("INVALID_FIELD")

def integer(obj,k,minimum=0):
    if field(obj,k,int)<minimum:raise Invalid("INVALID_FIELD")

def timestamp(obj,k):
    v=field(obj,k,str)
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+06:00",v):raise ValueError()
        return datetime.fromisoformat(v)
    except ValueError:raise Invalid("INVALID_FIELD")

def strings(obj,keys):
    for k in keys.split():field(obj,k,str)

EXTRA={
"ANALYST_VERDICT":"","BENEFICIARY_ADD":"","BILL_PAY":"biller_category","CARD_TXN":"card_id",
"DEVICE_CHANGE":"old_device_id new_device_id","LOGIN":"device_id geo","MFS_CASHOUT":"agent_id geo",
"PASSWORD_RESET":"device_id method","REMITTANCE_IN":"source_country","RULES_UPDATE":"",
"SALARY_CREDIT":"source","SESSION_END":"","SESSION_START":"","SIM_SWAP":"","TRANSFER":"device_id geo"}
MONEY={"TRANSFER","MFS_CASHOUT","CARD_TXN","BILL_PAY","REMITTANCE_IN","SALARY_CREDIT"}

DECISIONS={"APPROVE","HOLD","DECLINE"}
REASONS={"ACCOUNT_TAKEOVER","MULE_ACTIVITY","SOCIAL_ENGINEERING_SCAM","CARD_TESTING","DORMANT_REACTIVATION","NONE"}

def ruleset(obj,k):
    """A ruleset: version, default outcome and a list of English rules."""
    rs=field(obj,k,dict)
    if "version" not in rs or rs["version"] is None:raise Invalid("MISSING_FIELD")
    d=field(rs,"default",dict)
    enum(d,"decision",DECISIONS);enum(d,"reason",REASONS)
    for r in field(rs,"rules",list):
        field(r,"id",str);field(r,"priority",int);field(r,"enabled",bool);field(r,"text",str)

def check(e):
    if not isinstance(e,dict):raise Invalid("MALFORMED_JSON")
    field(e,"session_id",str);integer(e,"seq",1)
    t=field(e,"type",str)
    if t not in EXTRA:raise Invalid("UNKNOWN_TYPE")
    ts=timestamp(e,"ts");received=timestamp(e,"received_at")
    if received<ts:raise Invalid("INVALID_FIELD")
    strings(e,EXTRA[t])
    if t in MONEY or t in {"BENEFICIARY_ADD","DEVICE_CHANGE","LOGIN","PASSWORD_RESET","SIM_SWAP"}:
        c=field(e,"customer",dict)
        strings(c,"id home_geo")
        enum(c,"segment",{"STUDENT","SALARIED","BUSINESS","ELDERLY","EXPAT_FAMILY","GENERAL"})
        enum(c,"age_band",{"18-25","26-35","36-45","46-59","60+"})
        for k in ("account_age_days","last_active_days","avg_monthly_out"):integer(c,k)
    if t in MONEY:
        field(e,"account_id",str);integer(e,"amount",1)
    if t in {"TRANSFER","MFS_CASHOUT"} and "memo" in e:field(e,"memo",str,True)
    if t=="TRANSFER":
        enum(e,"rail",{"NPSB","BEFTN","RTGS","INTERNAL"})
        cp=field(e,"counterparty",dict);strings(cp,"account_id bank name")
        v=field(cp,"first_seen",str,True)
        if v is not None:
            try:
                if not re.fullmatch(r"\d{4}-\d\d-\d\d",v):raise ValueError()
                date.fromisoformat(v)
            except ValueError:raise Invalid("INVALID_FIELD")
    if t=="CARD_TXN":
        enum(e,"entry_mode",{"ONLINE","POS"})
        strings(field(e,"merchant",dict),"id category country")
    if t=="BENEFICIARY_ADD":strings(field(e,"beneficiary",dict),"account_id bank name")
    if t=="LOGIN":field(e,"success",bool)
    if t=="ANALYST_VERDICT":
        integer(e,"ref_seq",1);enum(e,"verdict",{"FRAUD","LEGIT"})
    if t=="RULES_UPDATE":ruleset(e,"rules")
    if t=="SESSION_START":
        if e["seq"]!=1:raise Invalid("INVALID_FIELD")
        c=field(e,"config",dict);timestamp(c,"night_start");timestamp(c,"night_end")
        integer(c,"hold_capacity_per_hour");integer(c,"gap_timeout_ms",1)
        for a in field(c,"accounts",list):
            strings(a,"account_id customer_id");integer(a,"balance")
        ruleset(c,"rules")
    return e
