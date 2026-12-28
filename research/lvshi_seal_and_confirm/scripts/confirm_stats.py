"""Locked confirmatory statistics, no I/O. Permutations move entire chart trajectories."""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import NormalDist
import numpy as np

from .cohort import CAREER, FILTERS, LAST_YEAR, MAX_AGE, SIDES, TIERS, partition

SEED, SWAPS = 20261230, 500
# Age here is Gregorian (year - birth_year). The app adds 1 to display its age.
ANNUAL = {
    'S1': (0, MAX_AGE, ('illness','surgery','accident')),
    'S2': (17, MAX_AGE, ('loss',)),
    'K9': (17, MAX_AGE, ('resign','jobloss','loss')),
    'B9': (17, MAX_AGE, ('loss',)),
    'M-02': (17, 41, ('marry',)),
    'liunian_cai_branch': (17, 41, ('marry',)),
    'R2': (22, 50, ('promo',)),
    'R4': (22, 50, ('promo',)),
}
ROOTS = tuple('prison_'+x for x in ('self_self','self_state','state_self','state_state'))
FAMILIES = {'A':tuple(ANNUAL)[:6], 'B':('R2','R4'),
            'C':ROOTS+('A1','A1_mother','A4','C5a','C5b','A2')}
PRIMARY = 'B/all'
SOIL = {'positive':('wealth_gain','startup','promo'), 'negative':('loss','jobloss')}


def byar(o,e,alpha=0.05):
    """Approximate Poisson O/E limits with exact zero-count upper endpoint."""
    if e<=0:return [None,None]
    z=NormalDist().inv_cdf(1-alpha/2)
    if not o:return [0.0,-math.log(alpha/2)/e]
    def bound(n,sign):
        return n*max(0.0,1-1/(9*n)+sign*z/(3*math.sqrt(n)))**3/e
    return [bound(o,-1),bound(o+1,+1)]


def bh(p):
    """Missing/ineligible slots padded with 1. Never shrink a prespecified family."""
    order=sorted(p,key=lambda k:p[k])
    q={}
    prev=1.0
    for i in range(len(order)-1,-1,-1):
        k=order[i]
        prev=min(prev,len(order)*p[k]/(i+1))
        q[k]=prev
    return q


def swaps(people):
    # First row is the observed assignment. Each subject moves once as a whole.
    groups=defaultdict(list)
    for i,p in enumerate(people):
        groups[p.sex,p.birth].append(i)
    m=np.broadcast_to(np.arange(len(people),dtype=np.int32),(SWAPS+1,len(people))).copy()
    rng=np.random.default_rng(SEED)
    mobile=0
    for cell in sorted(groups):
        cols=groups[cell]
        if len(cols)>1:
            mobile+=len(cols)
            m[1:,cols]=rng.permuted(m[1:,cols],axis=1)
    return m,mobile


def safe_ratio(o,e):
    return np.divide(o,e,out=np.full(np.shape(e),np.nan,dtype=float),where=np.asarray(e)>0)


def records(n_people,n_pos,den,exposed,o,e):
    o,e=int(o),float(e)
    return dict(N=int(n_pos), n_eligible_persons=int(n_people), denominator=int(den),
                exposed=int(exposed),coverage_pct=100*int(exposed)/int(den) if den else None,
                O=o,E=e,effect=o/e if e else None,ci95=byar(o,e),metric='O/E')


def inference(out,trace,mobile,*,cells_ok=True,two_sided=False,missing=None):
    obs=trace[0]
    null=trace[1:][np.isfinite(trace[1:])]
    if len(null) and np.isfinite(obs):
        # Treat numerical ties as ties. Null for ratio is 1, for interaction is 0.
        comp=np.abs(null-1) if two_sided else null
        level=abs(obs-1) if two_sided else obs
        p=(1+int(np.count_nonzero(comp>=level-1e-12)))/(1+len(null))
    else:
        p=None
    reasons=[]
    if not out['n_eligible_persons']:reasons.append(missing or 'no_eligible_subjects')
    if out['N']<50:reasons.append('N_lt_50')
    if not cells_ok:reasons.append('E_lt_15')
    if not np.isfinite(obs):reasons.append('undefined_effect')
    if len(null)<450:reasons.append('insufficient_valid_permutations')
    if not mobile or (len(null) and np.ptp(null)<1e-12):reasons.append('no_exchange_variation')
    out.update(p_swap=p,swap_null_mean=float(np.mean(null)) if len(null) else None,
               swaps_valid=int(len(null)),exchangeable_people=mobile,gate_reasons=reasons,
               test='two_sided_absolute_deviation' if two_sided else 'upper',
               gate='untestable' if not out['n_eligible_persons'] else 'downgraded' if reasons else 'eligible',
               q_bh=None,bh_family_M=None,verdict='descriptive_only')
    return out


def history_match(p,key):
    if key in ROOTS:
        if not p.documented or p.fixed['root_cell'] is None:return None
        return p.fixed['root_cell']==key[len('prison_'):], 'prison' in p.documented
    if key=='A4':
        return (p.fixed['A4'],p.divorced) if p.ever_married else None
    if key=='A2':
        return (p.fixed['A2'],p.career=='gov') if p.career in CAREER else None
    raise KeyError(key)


def static_test(people,key):
    raw=[(p,history_match(p,key)) for p in people]
    raw=[(p,x,y) for p,xy in raw if xy is not None for x,y in (xy,)]
    cohort=[(p,x,y) for p,x,y in raw if p.birth is not None and p.sex in ('男','女')]
    pi,mobile=swaps([p for p,_,_ in cohort])
    x=np.array([x for _,x,_ in cohort],dtype=bool)
    y=np.array([y for _,_,y in cohort],dtype=bool)
    strata=defaultdict(list)
    for i,(p,_,_) in enumerate(cohort):strata[p.sex,p.birth//10].append(i)
    # Within the same (sex,birth year), permuting fixed masks leaves E invariant.
    expected=math.fsum(float(x[g].sum())*float(y[g].mean()) for g in strata.values())
    observed=x[pi[:,y]].sum(axis=1)
    out=records(len(cohort),y.sum(),len(x),x.sum(),observed[0],expected)
    out.update(unit='person',baseline='gender x birth_decade',unadjusted=dict(
        people=len(raw), positives=sum(int(y) for _,_,y in raw), exposed=sum(int(x) for _,x,_ in raw),
        joint=sum(int(x and y) for _,x,y in raw)),omitted_unknown_stratum=len(raw)-len(cohort))
    return inference(out,safe_ratio(observed,np.full(SWAPS+1,expected)),mobile,
                     cells_ok=expected>=15,two_sided=key in ROOTS,
                     missing='no_known_career_type' if key=='A2' else None)


def endpoint(p,cats,lo,hi,first=False):
    ages=set().union(*(p.ages.get(name,()) for name in cats))
    if first and ages:ages={min(ages)}  # earliest BEFORE the window restriction
    return {age for age in ages if lo<=age<=hi}


def trajectory(pop,pi,feature,targets,lo,hi):
    """One outcome track. All donors in an exact-year stratum share the age support.

    For a joint parent test, targets can be empty on one side. Both tracks use the
    same permutation, but side-specific age rates and recipient eligibility.
    """
    n=len(pop)
    active=np.array([bool(t) for t in targets],dtype=bool)
    ages=np.arange(lo,hi+1)
    birth=np.array([p.birth for p in pop],dtype=int)
    span=ages[None,:]+birth[:,None]<=LAST_YEAR
    y=np.zeros(span.shape,dtype=bool)
    x=np.zeros(span.shape,dtype=bool)
    for i,p in enumerate(pop):
        for a in targets[i]:y[i,a-lo]=True
        for age in range(lo,min(hi,LAST_YEAR-p.birth)+1):
            hit=p.annual[age][feature]
            if hit is None:raise ValueError("unknown chart entered eligible trajectory")
            x[i,age-lo]=hit
    if np.any(y & ~span):raise ValueError("event outside nominal observation window")
    expected_by_donor=np.zeros(n)
    for d in np.unique(birth//10):
        rows=birth//10==d
        denom=span[rows & active].sum(axis=0)
        count=y[rows & active].sum(axis=0)
        rate=np.divide(count,denom,out=np.zeros(len(ages)),where=denom>0)
        expected_by_donor[rows]=(x[rows]*rate).sum(axis=1)
    i,j=np.nonzero(y)
    obs=x[pi[:,i],j].sum(axis=1)
    exp=expected_by_donor[pi[:,active]].sum(axis=1)
    out=records(active.sum(),len(i),span[active].sum(),x[active].sum(),obs[0],exp[0])
    out.update(unit='person_year',baseline='single_age x birth_decade',age=[lo,hi],feature=feature)
    return out,obs,exp


def annual_test(people,key):
    lo,hi,cats=ANNUAL[key]
    pop=[];t=[]
    for p in people:
        if key in ("K9","B9") and p.sex!='男':continue
        if key=="R4" and not p.dy:continue
        target=endpoint(p,cats,lo,hi,key=='M-02')
        if target:
            pop.append(p); t.append(target)
    pi,mob=swaps(pop)
    out,o,e=trajectory(pop,pi,key,t,lo,hi)
    return inference(out,safe_ratio(o,e),mob,cells_ok=e[0]>=15,
                     missing='no_eligible_promo_with_dayun' if key=='R4' else None)


def parents(people,features):
    """features maps actual side to chart rule, including opposite-side placebo."""
    requires_dy=any(not v.startswith('grave_') for v in features.values())
    tracks={s:[] for s in features}
    pop=[]
    for p in people:
        if requires_dy and not p.dy:continue
        goals={s:endpoint(p,(s,),1,60) for s in tracks}
        if any(goals.values()):
            pop.append(p)
            for s in tracks:tracks[s].append(goals[s])
    pi,mob=swaps(pop)
    pieces={}
    total_o=np.zeros(SWAPS+1,dtype=int)
    total_e=np.zeros(SWAPS+1)
    for side,name in features.items():
        t,o,e=trajectory(pop,pi,name,tracks[side],1,60)
        pieces[side]=t
        total_o+=o
        total_e+=e
    add=lambda field:sum(x[field] for x in pieces.values())
    out=records(len(pop),add("N"),add("denominator"),add("exposed"),total_o[0],total_e[0])
    out.update(unit="parent_side_year",baseline="side x single_age x birth_decade",tracks=pieces)
    return inference(out,safe_ratio(total_o,total_e),mob,cells_ok=total_e[0]>=15,
                     missing='no_side_specific_death_with_dayun' if requires_dy else None)


def soil_test(people,key):
    """Move the seasonal selection with the chart. Refit rates for each permuted subset.

    Wet/dry at a given Gregorian year is shared by everyone. Permuting only *inside*
    the selected season would give a constant placebo, so the sampling frame is
    the union of both outcome frames, before the chart-dependent restriction.
    """
    arms = ('wet','dry') if key=='C5a' else ('dry','wet')
    pop=[];targets=[]
    for p in people:
        sides={side:endpoint(p,cats,18,50) for side,cats in SOIL.items()}
        if any(sides.values()):
            pop.append(p)
            targets.append(sides)
    n=len(pop)
    pi,mobile=swaps(pop)
    season=np.array([p.fixed[key] for p in pop],dtype=bool)
    ages=np.arange(18,51)
    birth=np.array([p.birth for p in pop],dtype=int)
    span=birth[:,None]+ages<=LAST_YEAR
    # The annual arm at a given age is invariant for donors with the same birth year.
    x={arm:np.zeros_like(span) for arm in arms}
    for i,p in enumerate(pop):
        for j,a in enumerate(ages):
            if span[i,j]:
                for arm in arms:x[arm][i,j]=p.annual[int(a)][arm]
    bins=np.unique(birth//10,return_inverse=True)[1][:,None]*len(ages)+np.arange(len(ages))
    bins=bins.astype(int)
    width=int(bins.max())+1 if n else 0
    cols={}; d=np.zeros(SWAPS+1);interval=[0.,0.]
    total_pos=np.zeros_like(span)
    for side in SOIL:
        y=np.zeros_like(span)
        for i,row in enumerate(targets):
            for a in row[side]:y[i,a-18]=True
        total_pos|=y
        active=y.any(axis=1)
        selected=season & active
        # Compute rates using the current seasonal subset and the current outcome only.
        obs=np.zeros((2,SWAPS+1),dtype=int)
        exp=np.zeros((2,SWAPS+1))
        if n and season.any() and active.any():
            for b,perm in enumerate(pi):
                sel=season[perm] & active
                if not sel.any():continue
                at_risk=sel[:,None] & span
                events=sel[:,None] & y
                den=np.bincount(bins[at_risk],minlength=width)
                num=np.bincount(bins[events],minlength=width)
                rate=np.divide(num,den,out=np.zeros(width),where=den>0)
                for j,name in enumerate(arms):
                    obs[j,b]=(events & x[name]).sum()
                    exp[j,b]=rate[bins[at_risk & x[name]]].sum()
        for j,name in enumerate(arms):
            cell=records(selected.sum(),y[selected].sum(),span[selected].sum(),
                         x[name][selected].sum(),obs[j,0],exp[j,0])
            cols[side+'_'+name]=cell
            sign=(1 if j==0 else -1)*(1 if side=='positive' else -1)
            d+=sign*safe_ratio(obs[j],exp[j])
            band=byar(obs[j,0],exp[j,0],alpha=.05/4)
            if band[0] is not None:
                interval[0]+=sign*band[0 if sign==1 else 1]
                interval[1]+=sign*band[1 if sign==1 else 0]
    soils=(x['wet'] | x['dry']) & season[:,None]
    union=int((total_pos & soils).sum())
    valid=bool(np.isfinite(d[0]))
    out=records(season.sum(),union,span[season].sum(),soils.sum(),
                sum(c['O'] for c in cols.values()),sum(c['E'] for c in cols.values()))
    out.update(metric='D',unit='unique_earth_event_person_year',age=[18,50],
               baseline="season x outcome x single_age x birth_decade",favored=arms[0],
               cells=cols,effect=float(d[0]) if valid else None,
               ci95=interval if valid else [None,None],ci_method='Bonferroni-Byar envelope',
               exchange_pool_size=n)
    return inference(out,d,mobile,cells_ok=all(c['E']>=15 for c in cols.values()))


def adjust(tests,is_primary):
    for group,keys in FAMILIES.items():
        ps={k:tests[k]['p_swap'] if tests[k]['gate']=='eligible' else 1.0 for k in keys}
        adjusted=bh(ps)
        for key in keys:
            t=tests[key]
            eligible=t['gate']=='eligible'
            t.update(bh_family=group,bh_family_M=len(keys),bh_input=ps[key],
                     q_bh=adjusted[key] if eligible else None)
            if not is_primary:
                t['verdict']='sensitivity_only'
            elif not eligible:
                t['verdict']=t['gate']
            else:
                null=0 if t['metric']=='D' else 1
                direction=t['effect']>null or (key in ROOTS and t['effect']<null)
                t['verdict']='passes_prespecified_screen' if direction and adjusted[key]<=.05 else 'not_passed'


def evaluate_subset(people,is_primary):
    timed=[p for p in people if p.birth is not None and p.sex in ('男','女')]
    rows={k:annual_test(timed,k) for k in ANNUAL}
    rows.update({k:static_test(people,k) for k in ROOTS+('A4','A2')})
    for k in ('C5a','C5b'):
        rows[k]=soil_test(timed,k)
    rows['A1']=parents(timed,{s:'A1_'+s for s in SIDES})
    rows['A1_mother']=parents(timed,{'mother':'A1_mother'})
    controls={'A1_father':parents(timed,{'father':'A1_father'})}
    for s,other in zip(SIDES,reversed(SIDES)):
        for typ in ('L16','wrong','grave'):
            controls[typ+'_'+s]=parents(timed,{s:typ+'_'+s})
        controls['grave_cross_'+s]=parents(timed,{s:'grave_'+other})
    controls['A1_cross']=parents(timed,{s:'wrong_'+s for s in SIDES})
    controls['L16_combined']=parents(timed,{s:'L16_'+s for s in SIDES})
    adjust(rows,is_primary)
    return dict(n_people=len(people),n_time_stratifiable=len(timed),
                n_with_dayun=sum(int(p.dy) for p in timed),
                n_identity=sum(int(p.identity) for p in people),
                n_label_bad=sum(int(p.bad) for p in people),
                n_unique_root=sum(int(p.fixed['root_cell'] is not None) for p in people),
                n_root_ambiguous=sum(int(p.fixed['root_reason']=='ambiguous') for p in people),
                n_root_no_pair=sum(int(p.fixed['root_reason']=='no_pair') for p in people),
                tests=rows,descriptive_controls=controls)


def evaluate(people):
    from copy import deepcopy
    output={}; cache={}
    for tier in TIERS:
        for mask in FILTERS:
            cohort=list(partition(people,tier,mask))
            name=tier+'/'+mask
            indices=tuple(p.uid for p in cohort)
            # Same participants imply the exact same statistic and shuffled assignments.
            if indices not in cache:cache[indices]=evaluate_subset(cohort,False)
            entry=deepcopy(cache[indices])
            adjust(entry['tests'],name==PRIMARY)
            entry['role']='primary' if name==PRIMARY else 'sensitivity'
            output[name]=entry
    return dict(primary=PRIMARY,seed=SEED,permutations=SWAPS,reference_end=LAST_YEAR,
                families=FAMILIES,subsets=output,
                notice="Group-level associations only. Timing is conditional on recorded events. "
                       "Prior Lvshi source overlap possible for S1, S2, K9, B9. "
                       "Do not infer causation, individual likelihood or predictive accuracy.")
