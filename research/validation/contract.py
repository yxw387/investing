"""Export the v0.4.2 authoring shape for editors. Semantic rules live in record/dependencies."""
import json
from .dependencies import ARITY
from .record import REQUIRED, DECISIONS, VERSION
from .schema import PROFILES

TEXT = dict(type='string',minLength=1)
DATE = dict(type='string',format='date')
VALUE = dict(type=['number','null'])


def array(item=TEXT,minimum=0):
    return dict(type='array',items=item,minItems=minimum)


def obj(**fields):
    return dict(type='object',properties=fields,required=list(fields))


def schema():
    source=obj(id=TEXT,locator=TEXT,period_end=DATE,published_at=DATE,amends=dict(type=['string','null']))
    fact=obj(id=TEXT,source_id=TEXT,metric=TEXT,currency=TEXT,period=DATE,unit=TEXT,location=TEXT,raw_value=VALUE)
    metric=obj(id=TEXT,op=dict(enum=sorted(ARITY)),inputs=array(TEXT,2),value=VALUE)
    assumption=obj(id=TEXT,kind=dict(const='investor_assumption'),statement=TEXT,value=dict(type='number'))
    claim=obj(id=TEXT,kind=dict(enum=['fact','management_guidance','ai_inference','investor_assumption']),
              statement=TEXT,refs=array(TEXT,1))
    thesis=obj(thesis_id=TEXT,statement=TEXT,confidence_basis=TEXT,supporting_evidence=array(TEXT,1),
               contradicting_evidence=array(TEXT,1),key_metrics=array(TEXT,1),invalidation_conditions=array(TEXT,1),
               next_review_trigger=TEXT)
    decision=obj(category=dict(enum=sorted(DECISIONS)),question=TEXT,why=TEXT,options=array(TEXT,2),
                 supporting_evidence=array(TEXT,1),contradicting_evidence=array(),valuation_impact=TEXT,urgency=TEXT)
    record=obj(research_id=TEXT,schema_version=dict(const=VERSION),author=TEXT,company=TEXT,
               security_identity=obj(ticker=TEXT,cik=TEXT,company=TEXT,currency=TEXT,security=TEXT),
               research_type=dict(enum=sorted(PROFILES)),research_date=DATE,information_cutoff=DATE,
               sources=array(source,1),financial_facts=array(fact,1),calculated_metrics=array(metric),
               assumptions=array(assumption),claims=array(claim,1),investment_theses=array(thesis),
               counter_evidence=array(),invalidation_conditions=array(),valuation_reference=dict(type=['string','null']),
               risks=array(),catalysts=array(),monitoring_requirements=array(obj(metric=TEXT,next_review=DATE),1),
               unresolved_questions=array(),human_decisions=array(decision),
               validation_status=dict(enum=['DRAFT','REVIEW_PENDING','PASS','BLOCKED','HUMAN REVIEW']))
    assert set(record['required'])==set(REQUIRED)
    record['$schema']='https://json-schema.org/draft/2020-12/schema'
    return record


if __name__=='__main__':
    print(json.dumps(schema(),indent=2))
