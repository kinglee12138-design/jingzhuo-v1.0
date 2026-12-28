"""One-shot Lü confirmation runner. Default: no action. No dynamic dataset paths."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0,str(HERE))
from scripts import seal_guard as guard

EXPECTED={"A":2462,"B":1859,"B-Strict":1618}


def dependencies():
    versions={k:importlib.metadata.version(k) for k in ('numpy','lunar-python')}
    if versions!={'numpy':'2.0.2','lunar-python':'1.4.9'}:
        raise guard.GateError("Runtime differs from the locked requirements")
    return versions


def synthetic_rows():
    """Fictional deterministic dates and outcomes, deliberately independent of live inputs."""
    from lunar_python import Solar
    kinds=('loss','promo','illness','surgery','accident','jobloss','marry','death_parent',
           'prison','startup','wealth_gain','divorce','resign')
    for i in range(96):
        b=1962+12*((i//2)%3)
        m=1+(i*7+i//11)%12
        d=1+(i*5+i//7)%27
        h=1+(i*9)%22
        ec=Solar.fromYmdHms(b,m,d,h,17,0).getLunar().getEightChar()
        ec.setSect(2)
        events=[]
        for j in range(6):
            cat=kinds[(3*i+5*j)%len(kinds)]
            events.append(dict(cat=cat,year=b+19+((13*i+7*j)%19),subject='self',
                               year_precision='exact',quote="父" if i%2 else "母"))
        yield dict(id="SYN-%03d"%i,bazi=[ec.getYear(),ec.getMonth(),ec.getDay(),ec.getTime()],
            gender='男' if i%2 else '女', bazi_ok=True,
            birth_date=[b,m,d,h,17],birth_year=b if i%17 else None,
            birth_year_source="text" if i%4==0 else "pillars",
            exclude_from_sealed=i==3,identity_uncorroborated=i%11==0,
            bazi_marked_bad_by_labeler=i%7==0,events=events,
            static={"career_type":("gov","free","biz","corp")[i%4]})


def lines(payload):
    for row in payload.splitlines():
        if row.strip():
            obj=json.loads(row)
            if not isinstance(obj,dict):
                raise ValueError("Non-object row")
            yield obj


def analyze(rows,engine,*,synthetic):
    from scripts import cohort, confirm_stats as stats, lvshi_confirm_features as features
    people,flow=cohort.prepare(rows,features,engine)
    if not synthetic:
        counts={t:len(list(cohort.partition(people,t,"all"))) for t in cohort.TIERS}
        if counts!=EXPECTED or flow.get("input_rows")!=2693 or flow.get("excluded_sealed")!=6:
            raise guard.GateError("Cohort audit differs from reviewed sizes, receipt retained")
    results=stats.evaluate(people)
    results.update(mode="synthetic_only" if synthetic else "sealed_once",flow=flow)
    return results


def encode(obj):
    return (json.dumps(obj,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dry-run-synthetic',action='store_true',help='No corpus or manifest access')
    mode.add_argument('--confirm-sealed',action='store_true',help='Consumes the reviewed single opening')
    args=parser.parse_args(argv)
    try:
        lock=guard.check_public(ROOT)
        versions=dependencies()
        from scripts import lvshi_confirm_features as features
        engine=features.load_engine(guard.safe(ROOT,guard.ENGINE))
        if args.dry_run_synthetic:
            result=analyze(synthetic_rows(),engine,synthetic=True)
            result.update(locked_inputs_sha256=lock,versions=versions)
            print(encode(result).decode(),end='')
        else:
            receipt,payload,proof=guard.open_once(ROOT,lock)
            result=analyze(lines(payload),engine,synthetic=False)
            result.update(provenance=proof,versions=versions)
            raw=encode(result)
            guard.exclusive_write(receipt/'results.json',raw)
            guard.exclusive_write(receipt/'results.sha256',
                                  (guard.digest(raw)+'  results.json\n').encode())
            print("Aggregate report written. Single-use entry consumed.")
        return 0
    except guard.GateError as exc:
        print("STOP:",str(exc),file=sys.stderr)
    except Exception as exc:
        # Do not echo a record, a quote, a date, or an exception containing input text.
        print("STOP:",type(exc).__name__,"Check inputs offline. Never retry a claimed run.",file=sys.stderr)
    return 2


if __name__=='__main__':
    raise SystemExit(main())
