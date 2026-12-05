"""出境名單端點；規則文字只回給本機同源前端，不寫日誌、不進錯誤回應。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from hybrid_gateway.exposure import EMPTY_RULES, RuleSet, valid_rule_text
from hybrid_gateway.vault import Rule, RuleDuplicate, RuleLimit, RulesUnavailable

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


class RuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    list: Literal["allow", "mask", "deny"]
    text: Annotated[str, Field(min_length=2, max_length=200)]

    @field_validator("text")
    @classmethod
    def acceptable(cls, value, info):
        if not valid_rule_text(info.data.get("list", "deny"), value):
            raise ValueError("規則不合格")
        return value


class RuleList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rules: list[Rule]


def unavailable():
    return JSONResponse({"code": "RULES_UNAVAILABLE"}, status_code=503, headers=NO_STORE)


def load_rules(state) -> RuleSet:
    """未初始化（庫不存在）視為空名單；庫存在卻不可用或任一列讀不出一律不可用，交由判定鏈 fail-closed。"""
    vault = state.vault
    if vault is None:
        path = state.settings.vault_path
        return EMPTY_RULES if path is None or not path.exists() else RuleSet.unavailable()
    try:
        rules = vault.list_rules()
    except Exception:
        return RuleSet.unavailable()
    pick = lambda kind: tuple(r.text for r in rules if r.list == kind)  # noqa: E731
    return RuleSet(allow=pick("allow"), mask=pick("mask"), deny=pick("deny"))


@router.get("/v1/rules", response_model=RuleList)
def list_rules(request: Request, response: Response):
    state = request.app.state
    if state.vault is None:
        if load_rules(state).available:
            response.headers.update(NO_STORE)
            return RuleList(rules=[])
        return unavailable()
    try:
        rules = state.vault.list_rules()
    except RulesUnavailable:
        return unavailable()
    response.headers.update(NO_STORE)
    return RuleList(rules=rules)


@router.post("/v1/rules", response_model=Rule, status_code=201)
def create_rule(body: RuleCreate, request: Request, response: Response):
    vault = request.app.state.vault
    if vault is None:
        return unavailable()
    try:
        rule = vault.add_rule(body.list, body.text)
    except RuleDuplicate:
        return JSONResponse({"code": "RULE_DUPLICATE"}, status_code=409, headers=NO_STORE)
    except RuleLimit:
        return JSONResponse({"code": "RULE_LIMIT"}, status_code=409, headers=NO_STORE)
    except (RulesUnavailable, ValueError):
        return unavailable()
    response.headers.update(NO_STORE)
    return rule


@router.delete("/v1/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")], request: Request):
    vault = request.app.state.vault
    if vault is None:
        return unavailable()
    try:
        deleted = vault.delete_rule(rule_id)
    except RulesUnavailable:
        return unavailable()
    if not deleted:
        return JSONResponse({"code": "RULE_NOT_FOUND"}, status_code=404, headers=NO_STORE)
    return Response(status_code=204, headers=NO_STORE)
