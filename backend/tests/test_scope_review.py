"""Adversarial R03 scope-review contracts and pipeline gate tests."""
from copy import deepcopy
from uuid import uuid4
import pytest
from app.services.scope_review import ScopeReviewService, ScopeValidationError
from app.services.pipeline import Pipeline, NeedsReview, fingerprint

def make_plan():
    return {
        "topic":"Binary Search", "education_level":"class_11_12",
        "scope":"Teach the algorithm and relevant learning outcomes",
        "subtopics":[
            {"id":"overview","title":"Algorithm overview","research_queries":["binary search overview"],
             "objectives":[{"id":"overview_obj","kind":"concept","description":"Explain the sorted-data search mechanism"}]},
            {"id":"procedure","title":"Search procedure","research_queries":["binary search steps"],
             "objectives":[{"id":"steps_obj","kind":"steps","description":"Apply iterative search steps to a sorted array"}]},
        ], "exclusions":["Advanced implementation optimizations"],
    }

def audit_for(plan):
    return {"topic":plan["topic"],"education_level":plan["education_level"],
        "plan_fingerprint":ScopeReviewService.fingerprint_plan(plan["topic"],plan["education_level"],plan),
        "complete":True,"summary":"All essential scope elements are represented.","findings":[]}

def test_procedural_objective_does_not_require_definition():
    value=make_plan()
    assert ScopeReviewService.validate_plan(value["topic"],value["education_level"],value)
    assert value["subtopics"][1]["objectives"][0]["kind"]=="steps"

@pytest.mark.parametrize("exclusion",["Binary Search","Search procedure","Algorithm overview"])
def test_required_topic_cannot_be_hidden_in_exclusions(exclusion):
    value=make_plan(); value["exclusions"]=[exclusion]
    with pytest.raises(ScopeValidationError,match="Exclusion contradicts"):
        ScopeReviewService.validate_plan(value["topic"],value["education_level"],value)

def test_omitted_core_subtopic_is_blocked():
    value=make_plan(); audit=audit_for(value); audit["complete"]=False
    audit["findings"]=[{"kind":"omitted_subtopic","severity":"blocking",
        "description":"An essential sorted-input prerequisite is omitted.",
        "suggested_subtopic":"Sorted input prerequisite"}]
    with pytest.raises(ScopeValidationError,match="incomplete"):
        ScopeReviewService.validate_audit(value["topic"],value["education_level"],value,audit)


@pytest.mark.parametrize("kind", ["omitted_subtopic", "exclusion_conflict", "missing_prerequisite", "objective_gap", "topic_drift"])
def test_core_scope_findings_cannot_be_downgraded_to_warning(kind):
    value=make_plan(); audit=audit_for(value)
    audit["findings"]=[{"kind":kind,"severity":"warning",
        "description":"A required element of the requested learning scope is missing."}]
    with pytest.raises(ScopeValidationError,match="incomplete"):
        ScopeReviewService.validate_audit(value["topic"],value["education_level"],value,audit)

def test_missing_prerequisite_is_blocked():
    value=make_plan(); audit=audit_for(value); audit["complete"]=False
    audit["findings"]=[{"kind":"missing_prerequisite","severity":"blocking",
        "description":"Learners need sorted-array knowledge before this algorithm.",
        "suggested_subtopic":"Sorted arrays"}]
    with pytest.raises(ScopeValidationError,match="incomplete"):
        ScopeReviewService.validate_audit(value["topic"],value["education_level"],value,audit)

def test_weak_objective_and_empty_objectives_are_rejected():
    value=make_plan(); value["subtopics"][1]["objectives"]=[]
    with pytest.raises(ScopeValidationError,match="Malformed topic plan"):
        ScopeReviewService.validate_plan(value["topic"],value["education_level"],value)

def test_topic_drift_is_rejected():
    value=make_plan(); value["topic"]="Graph Theory"
    with pytest.raises(ScopeValidationError,match="changed the requested topic"):
        ScopeReviewService.validate_plan("Binary Search","class_11_12",value)

def test_cached_audit_for_old_plan_is_stale():
    value=make_plan(); audit=audit_for(value); changed=deepcopy(value)
    changed["subtopics"].append({"id":"complexity","title":"Time complexity","research_queries":["binary search complexity"],
        "objectives":[{"id":"complexity_obj","kind":"application","description":"Analyze the number of comparisons"}]})
    with pytest.raises(ScopeValidationError,match="Stale scope audit"):
        ScopeReviewService.validate_audit(changed["topic"],changed["education_level"],changed,audit)

def test_malformed_audit_and_hallucinated_reference_fail_closed():
    value=make_plan()
    with pytest.raises(ScopeValidationError,match="Malformed scope audit"):
        ScopeReviewService.validate_audit(value["topic"],value["education_level"],value,{"complete":True})
    audit=audit_for(value); audit["findings"]=[{"kind":"objective_gap","severity":"warning",
        "description":"The objective could be more specific.","affected_subtopic_id":"invented"}]
    with pytest.raises(ScopeValidationError,match="hallucinated"):
        ScopeReviewService.validate_audit(value["topic"],value["education_level"],value,audit)

class Store:
    def __init__(self): self.values={}; self.events=[]
    async def check_cancelled(self): pass
    async def get(self,key): return deepcopy(self.values.get(key))
    async def put(self,key,value): self.values[key]=deepcopy(value)
    async def replace(self,key,value): self.values[key]=deepcopy(value)
    async def progress(self,stage,details): self.events.append((stage,deepcopy(details)))

class Planner:
    async def plan(self,topic,level): return make_plan()

class Reviewer:
    VERSION=ScopeReviewService.VERSION
    def __init__(self,blocked=False): self.calls=0; self.blocked=blocked
    def validate_plan(self,topic,level,value): return ScopeReviewService.validate_plan(topic,level,value)
    def validate_audit(self,topic,level,value,audit): return ScopeReviewService.validate_audit(topic,level,value,audit)
    async def review(self,topic,level,value):
        self.calls+=1; result=audit_for(value)
        if self.blocked:
            result["complete"]=False
            result["findings"]=[{"kind":"omitted_subtopic","severity":"blocking",
                "description":"A core learning outcome is missing from the plan."}]
        return result

class NoResearch:
    def __init__(self): self.calls=0
    async def search(self,*args): self.calls+=1; return []

@pytest.mark.asyncio
async def test_blocked_scope_prevents_research_and_records_audit_failure():
    store=Store(); research=NoResearch()
    worker=Pipeline(store,coverage=Planner(),scope_review=Reviewer(blocked=True),research=research)
    with pytest.raises(NeedsReview,match="scope validation failed"):
        await worker.run({"id":str(uuid4()),"topic":"Binary Search","education_level":"class_11_12"})
    assert research.calls==0
    assert any(stage=="needs_review" and details.get("scope_gate")=="blocked" for stage,details in store.events)

@pytest.mark.asyncio
async def test_cached_plan_and_audit_are_revalidated_without_reviewer_call():
    store=Store(); value=make_plan(); reviewer=Reviewer()
    await store.put("v1/plan/"+fingerprint(["Binary Search","class_11_12"]),value)
    key="v1/scope-audit/"+fingerprint([ScopeReviewService.VERSION,"Binary Search","class_11_12",value])
    await store.put(key,audit_for(value))
    worker=Pipeline(store,coverage=Planner(),scope_review=reviewer,research=NoResearch())
    with pytest.raises(NeedsReview,match="No trusted evidence"):
        await worker.run({"id":str(uuid4()),"topic":"Binary Search","education_level":"class_11_12"})
    assert reviewer.calls==0
