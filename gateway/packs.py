"""Declarative, operator-installed domain packs. No executable pack plugins."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
PREFIX_NAME = re.compile(r"^[a-z]{1,16}$")
OUTCOMES = frozenset({"complete","partial","blocked","failed","no_new_knowledge"})
REQUIRED_MODES = {"bootstrap","investigate","refresh"}

@dataclass(frozen=True)
class Entity:
    prefix: str
    statuses: frozenset
    evidence_statuses: frozenset
    version_statuses: frozenset
    preferred_statuses: frozenset
    stale_statuses: frozenset

@dataclass(frozen=True)
class Pack:
    id: str
    root: Path
    entities: dict
    resource_kind: str
    case_kind: str
    finding_kind: str
    run_kind: str
    receipt_key: str
    prepare_order: tuple
    workflow_files: dict
    template_files: dict
    freshness_days: int
    discovery_summary: str
    start_hint: str
    relation_weights: dict
    ranking: dict

    @property
    def storage_signature(self):
        # Only storage invariants; instructions and ranking can evolve independently.
        shape = {"entities": {k: {"prefix": v.prefix, "statuses": sorted(v.statuses),
            "evidence_statuses": sorted(v.evidence_statuses),
            "version_statuses": sorted(v.version_statuses)} for k,v in self.entities.items()},
            "roles": [self.resource_kind,self.case_kind,self.finding_kind,self.run_kind],
            "receipt_key": self.receipt_key}
        return hashlib.sha256(json.dumps(shape,sort_keys=True,separators=(",",":")).encode()).hexdigest()

    @property
    def prefix_map(self):
        return {k:v.prefix for k,v in self.entities.items()}

    @property
    def statuses(self):
        return set().union(*(v.statuses for v in self.entities.values()))

    def text(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ValueError("Pack file must be inside pack directory")
        if path.stat().st_size > 32768:
            raise ValueError("Pack instruction file exceeds 32 KiB")
        return path.read_text(encoding="utf-8")

    def workflow(self,name):
        if name not in self.workflow_files:
            raise ValueError("Unknown workflow")
        return self.text(self.workflow_files[name])

    def template(self,name):
        if name not in self.template_files:
            raise ValueError("Unknown template")
        return self.text(self.template_files[name])

def string_set(values):
    if not isinstance(values,list) or not values or not all(isinstance(x,str) and NAME.fullmatch(x) for x in values):
        raise ValueError("Expected nonempty list of status names")
    if len(values)!=len(set(values)):
        raise ValueError("Duplicate status")
    return frozenset(values)

def load_pack(path):
    root = Path(path).resolve()
    with (root / "pack.toml").open("rb") as f:
        data = tomllib.load(f)
    ident=data["id"]
    if data.get("format")!=1 or not isinstance(ident,str) or not NAME.fullmatch(ident):
        raise ValueError("Invalid pack id or format")
    entities={}
    for kind,raw in data["entities"].items():
        prefix=raw["prefix"]
        if not NAME.fullmatch(kind) or not isinstance(prefix,str) or not PREFIX_NAME.fullmatch(prefix):
            raise ValueError("Invalid entity or prefix")
        statuses=string_set(raw["statuses"])
        def subset(key):
            values=raw.get(key,[])
            if not isinstance(values,list) or any(not isinstance(v,str) or v not in statuses for v in values):
                raise ValueError("Invalid "+key)
            return frozenset(values)
        entities[kind]=Entity(prefix,statuses,subset("evidence_statuses"),
            subset("version_statuses"),subset("preferred_statuses"),subset("stale_statuses"))
    if not 4<=len(entities)<=12 or len({v.prefix for v in entities.values()})!=len(entities):
        raise ValueError("Expected 4..12 entities with unique prefixes")
    roles=data["roles"]
    role_values=[roles[k] for k in ("resource","case","finding","run")]
    if len(set(role_values))!=4 or not all(k in entities for k in role_values):
        raise ValueError("Invalid roles")
    resource,case,finding,run=role_values
    if not {"pending","indexed"} <= entities[resource].statuses or entities[run].statuses!=OUTCOMES:
        raise ValueError("Resource needs pending/indexed; run statuses must match receipt outcomes")
    if "indexed" not in entities[resource].evidence_statuses:
        raise ValueError("Indexed resources require evidence")
    key=data.get("receipt_key","target")
    if key not in {"ticket","target"}:
        raise ValueError("receipt_key must be ticket or target")
    order=tuple(data["retrieval"]["order"])
    if set(order)!=set(entities) or len(order)!=len(entities) or order[0]!=resource:
        raise ValueError("Retrieval order must list every kind once, resource first")
    days=data["retrieval"].get("freshness_days",30)
    if type(days) is not int or not 1<=days<=3650:
        raise ValueError("Invalid freshness_days")
    # Relation names remain readable even if an operator later removes a
    # weight from the manifest. Only configured names can be newly asserted.
    weights={"related_to":0}
    raw_weights=data.get("relations",{})
    if not isinstance(raw_weights,dict) or len(raw_weights)>32:
        raise ValueError("Invalid relations")
    for name,weight in raw_weights.items():
        if not NAME.fullmatch(name) or name=="related_to" or type(weight) is not int or not -20<=weight<=20:
            raise ValueError("Invalid relation weight")
        weights[name]=weight
    ranking={"exact":120,"linked":90,"lexical":40,"verified":6,"stale_penalty":4}
    overrides=data["retrieval"].get("ranking",{})
    if not isinstance(overrides,dict) or not set(overrides)<=set(ranking):
        raise ValueError("Invalid ranking configuration")
    for name,value in overrides.items():
        if type(value) is not int or not 0<=value<=200:
            raise ValueError("Invalid ranking weight")
        ranking[name]=value
    if not ranking["exact"] > ranking["linked"]+20 or not ranking["linked"] > ranking["lexical"]+20:
        raise ValueError("Ranking must preserve exact > linked > lexical priority")
    workflows=data["workflows"]; templates=data["templates"]
    for mapping in (workflows,templates):
        if not isinstance(mapping,dict) or not all(NAME.fullmatch(k) and isinstance(v,str) for k,v in mapping.items()):
            raise ValueError("Invalid file mapping")
    if not REQUIRED_MODES<=set(workflows) or not set(entities)<=set(templates) or "inventory" not in templates:
        raise ValueError("Missing required workflows or templates")
    summary=data["discovery_summary"]; hint=data["start_hint"]
    if not isinstance(summary,str) or not 1<=len(summary)<=180 or not isinstance(hint,str) or not 1<=len(hint)<=1000:
        raise ValueError("Invalid pack hints")
    pack=Pack(ident,root,entities,resource,case,finding,run,key,order,
              workflows,templates,days,summary,hint,weights,ranking)
    for file in ["AGENTS.md",*workflows.values(),*templates.values()]:
        pack.text(file)
    return pack

def engineering_pack():
    return load_pack(ROOT / "packs" / "engineering")

def configured_pack():
    custom=os.environ.get("KB_PACK_DIR")
    name=os.environ.get("KB_PACK","engineering")
    if custom:
        return load_pack(custom)
    if name not in {"engineering","research"}:
        raise ValueError("Unknown built-in KB_PACK; mount a trusted KB_PACK_DIR for custom packs")
    return load_pack(ROOT / "packs" / name)
