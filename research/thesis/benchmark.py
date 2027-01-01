"""Labelled engineering checks. Candidate routing only, never a review signature."""
import json
from .ledger import assess

CASES=[
 ('support','actual','SUPPORTED','P3'),('neutral','actual','UNCHANGED','P3'),
 ('weaken','actual','WEAKENED','P2'),('challenge','actual','CHALLENGED','P1'),
 ('invalidate','actual','CHALLENGED','P0'),('neutral','clinical_failure','CHALLENGED','P0'),
 ('neutral','solvency','CHALLENGED','P0'),('neutral','major_dilution','CHALLENGED','P0'),
 ('neutral','hard_stop','CHALLENGED','P0'),('invalidate','delay','REVIEW_PENDING','P2'),
 ('invalidate','planned_capacity','REVIEW_PENDING','P2'),('invalidate','guidance','REVIEW_PENDING','P2'),
 ('invalidate','single_quarter','REVIEW_PENDING','P2'),('challenge','media','REVIEW_PENDING','P2'),
 ('neutral','missing','UNKNOWN','P3')]


def score():
    outcomes=[]
    for direction,kind,status,p in CASES:
        result,priority=assess(dict(direction=direction,kind=kind,source_type='media' if kind=='media' else 'SEC',
                                    verification_status='unavailable' if kind=='missing' else 'verified'))
        outcomes.append((result==status,priority==p,result,priority,p))
    critical=[x for x in outcomes if x[4]<'P2']
    return dict(n=len(outcomes),correct=sum(a and b for a,b,*_ in outcomes),major=len(critical),
                detected=sum(x[3]<'P2' for x in critical),missed=sum(x[3]>='P2' for x in critical),
                false_alerts=sum(x[3]<'P2' and x[4]>='P2' for x in outcomes),
                unknown=sum(x[2]=='UNKNOWN' for x in outcomes),cost=None)


if __name__=='__main__':
    print(json.dumps(score()))
