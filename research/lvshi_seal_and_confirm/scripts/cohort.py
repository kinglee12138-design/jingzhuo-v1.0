"""Cohort assembly. The feature producer receives no event, text, or outcome fields."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

LAST_YEAR = 2024
MAX_AGE = 120
TIERS = ("A", "B", "B-Strict")
FILTERS = ("all", "drop_identity", "drop_bad", "drop_both")
SIDES = ("father", "mother")
PARENT = {
    "father": re.compile("父|爸|爹|老爸|家父|父亲|丧父|克父|杀父"),
    "mother": re.compile("母|妈|娘|老妈|家母|母亲|丧母|克母"),
}
BOTH = re.compile("父母|双亲|爸妈")
HISTORY = {"one_marriage", "divorced", "remarried"}
CAREER = {"gov", "biz", "corp", "free"}


@dataclass
class Case:
    uid: str
    sex: str
    birth: Optional[int]
    strict: bool
    identity: bool
    bad: bool
    dy: bool
    ages: dict
    documented: set
    career: Optional[str]
    ever_married: bool
    divorced: bool
    fixed: dict
    annual: dict
    # No free text, chart, or quotes are written to the results.


def normalize_pillars(value):
    return list(value) if isinstance(value, list) and len(value) == 4 else []


def event_ages(row, birth, counts):
    """Only self/exact/dated target events. Duplicate person-year-endpoints collapse."""
    ages = defaultdict(set)
    if birth is None:
        return {}
    for ev in row.get('events') or []:
        if ev.get('subject') != "self":
            counts["event_not_self"] += 1
            continue
        year = ev.get('year')
        if (ev.get('year_precision') != "exact" or type(year) is not int
                or ev.get('year_conflict') or not 1000 <= year <= LAST_YEAR
                or not 0 <= year-birth <= MAX_AGE):
            counts["self_undated_conflicted_or_outside"] += 1
            continue
        cat = ev.get("cat")
        if not isinstance(cat,str) or cat in SIDES:
            raise ValueError("Unexpected event category")
        age = year-birth
        ages[cat].add(age)
        if cat == "death_parent":
            text = (ev.get('quote') or '') + ' ' + (ev.get('note') or '')
            sides = [s for s in SIDES if PARENT[s].search(text)]
            if len(sides) == 1 and not BOTH.search(text):
                ages[sides[0]].add(age)
            else:
                counts['parent_ambiguous'] += 1
    return dict(ages)


def date_fields(raw):
    if isinstance(raw, (tuple,list)):
        values = list(raw)
    elif isinstance(raw,dict):
        if ('minute' in raw and 'hour' not in raw) or ('second' in raw and 'minute' not in raw):
            return None
        values = [raw.get(k) for k in ('year','month','day')]
        values.extend(raw[k] for k in ('hour','minute','second') if k in raw)
    elif isinstance(raw,str):
        s=raw.strip()
        match=re.fullmatch(r'(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?(?:[ T]+(\d{1,2})(?::(\d{1,2})(?::(\d{1,2}))?)?)?',s)
        if match:
            values=[int(x) for x in match.groups() if x is not None]
        elif re.fullmatch(r'\d{8}(?:\d{2}){0,3}',s):
            values=[int(s[:4])]+[int(s[j:j+2]) for j in range(4,len(s),2)]
        else:
            return None
    else:
        return None
    if len(values) not in (3,4,5,6) or any(type(x) is not int for x in values):
        return None
    try:
        datetime(*values)
    except (ValueError,OverflowError):
        return None
    return values


def derive_start(row, pillars, birth, sex):
    """No inference from any dated event or from the 'dy' written next to an outcome."""
    from lunar_python import Solar
    if type(birth) is not int or sex not in ("男","女"):
        return None
    raw = row.get('birth_date')
    if raw is None:
        if not 1900 <= birth <= LAST_YEAR:
            return None
        # Inversion uses four pillars and independently fixed birth year only.
        # No event, narrative, or year from an event's annotation enters the choice.
        dates = {(s.getYear(), s.getMonth(), s.getDay())
                 for s in Solar.fromBaZi(*pillars, 2, 1900) if s.getYear() == birth}
        if len(dates) != 1:
            return None
        dt = list(dates.pop())
    else:
        dt = date_fields(raw)
        if not dt or dt[0] != birth:
            return None
    day = dt[:3]
    if len(dt) == 3:
        branch="子丑寅卯辰巳午未申酉戌亥".index(pillars[3][1])
        hours=[0,23] if branch==0 else [2*branch-1,2*branch]
        clocks=[(h,m,0) for h in hours for m in (0,59)]
    elif len(dt)==4:
        clocks=[(dt[3],0,0),(dt[3],59,0)]
    else:
        clocks=[(dt[3],dt[4],dt[5] if len(dt)==6 else 0)]
    candidates = set()
    for clock in clocks:
        cal = Solar.fromYmdHms(*day,*clock).getLunar().getEightChar()
        cal.setSect(2)
        if [cal.getYear(),cal.getMonth(),cal.getDay(),cal.getTime()] != list(pillars):
            return None
        start=cal.getYun(1 if sex=='男' else 0).getDaYun(2)[1].getStartYear()
        candidates.add(start-birth+1)
    if len(candidates)!=1 or min(candidates)<1:
        return None
    return candidates.pop()


def prepare(records, features, engine):
    counts = Counter()
    people=[]
    seen=set()
    for r in records:
        counts["input_rows"]+=1
        uid=r.get("id")
        if not isinstance(uid,str) or not uid or uid in seen:
            raise ValueError("Missing or non-unique person ID")
        seen.add(uid)
        if r.get('exclude_from_sealed'):
            counts["excluded_sealed"]+=1
            continue
        p=normalize_pillars(r.get("bazi"))
        if r.get('bazi_ok') is not True or not p or not all(p):
            counts["missing_or_bad_chart"]+=1
            continue
        if not features.valid_pillars(p):
            counts["malformed_ganzhi"]+=1
            continue
        sex=r.get('gender')
        dob=r.get('birth_year')
        if dob is not None and (type(dob) is not int or not 1000 <= dob <= LAST_YEAR):
            counts["invalid_birth_year"]+=1
            dob=None
        if sex not in ("男","女"):
            counts['unusable_sex']+=1
        ages=event_ages(r,dob,counts)
        static=r.get('static') or {}
        history=static.get('marriage_history')
        if dob is None:
            documented={e.get('cat') for e in r.get('events') or [] if e.get('subject')=='self'
                        and type(e.get('year')) is int and 1000<=e['year']<=LAST_YEAR
                        and e.get('year_precision')=='exact' and not e.get('year_conflict')}
        else:
            documented=set(ages)
        married=history in HISTORY or bool(documented & {'marry','divorce'})
        divorced=history in {'divorced','remarried'} or 'divorce' in documented
        career=static.get('career_type')
        if 'career_type' not in static:
            counts['missing_career_field']+=1
        start=derive_start(r,p,dob,sex) if dob is not None else None
        if dob is not None:
            counts['dayun_available' if start is not None else 'dayun_unknown']+=1
        chart={'bazi':p, 'gender':sex,'birth_year':dob,'start_age':start}
        if start is not None:
            counts['dayun_reverse_unique' if r.get("birth_date") is None else 'dayun_explicit']+=1
        fixed=features.static_features(chart,engine)
        annual={}
        if dob is not None and sex in ('男','女') and ages:
            years=range(dob,min(dob+MAX_AGE,LAST_YEAR)+1)
            computed=features.annual_features(chart,years,engine)
            if set(computed)!=set(years):
                raise ValueError("Incomplete calendar exposure")
            annual={y-dob:v for y,v in computed.items()}
        people.append(Case(uid,sex,dob,r.get("birth_year_source")=="pillars",
                           r.get('identity_uncorroborated') is True,
                           r.get('bazi_marked_bad_by_labeler') is True,
                           start is not None,ages,documented,career,married,divorced,fixed,annual))
    return sorted(people,key=lambda p:p.uid),dict(counts)


def partition(people,tier,mask):
    if tier not in TIERS or mask not in FILTERS:
        raise ValueError("unknown sensitivity")
    for p in people:
        if tier!="A" and p.birth is None:continue
        if tier=="B-Strict" and not p.strict:continue
        if mask in ('drop_identity','drop_both') and p.identity:continue
        if mask in ('drop_bad','drop_both') and p.bad:continue
        yield p
