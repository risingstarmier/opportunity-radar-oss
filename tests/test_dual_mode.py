from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from opportunity_radar.db import Base
from opportunity_radar.ingestion.packs import compose_starter_bundle
from opportunity_radar.llm import LLMClient
from opportunity_radar.models import Source
from opportunity_radar.notify import (
    get_notify_public,
    send_test_notification,
    update_notify_settings,
)
from opportunity_radar.settings import LLM_PROVIDERS, get_llm_public, update_llm_settings


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_choose_individual_starter_sources(db):
    opts = {"regions": ["cn-mainland", "hk-mo-tw"],"apply_profile": False}
    preview = compose_starter_bundle(db, **opts, dry_run=True)
    assert len(preview["sample_sources"]) == preview["matched_count"] > 12
    chosen = [s["slug"] for s in preview["sample_sources"][-2:]]
    result = compose_starter_bundle(db, **opts, selected_slugs=chosen)
    assert result["created"] == 2
    for invalid in ([], ["not-in-preview"]):
        with pytest.raises(ValueError):
            compose_starter_bundle(db, **opts, selected_slugs=invalid,replace_existing=True)
    assert set(db.scalars(select(Source.slug))) == set(chosen)


def test_existing_model_preserved(db):
    for key,preset in LLM_PROVIDERS.items():
        if key!="custom":
            assert preset["default_model"] in preset["models"]
    update_llm_settings(db, {"provider":"deepseek","model":"deepseek-chat"})
    assert get_llm_public(db)["model"]=="deepseek-chat"


def test_morning_delivery_credentials_stay_with_sender(db):
    defaults=get_notify_public(db)
    assert defaults["autopilot_time"]=="08:00"
    assert not defaults["autopilot_enabled"]
    update_notify_settings(db, {"channel":"email","smtp_user":"demo@qq.com",
        "email_to":"demo@qq.com","smtp_host":"smtp.qq.com","smtp_password":"placeholder"})
    with patch("opportunity_radar.notify._dispatch_to_channel",return_value=(False,"test")) as send:
        send_test_notification(db,{"smtp_host":"smtp.example.org"})
        assert send.call_args.kwargs["smtp_password"]==""
    update_notify_settings(db,{"smtp_user":"other@qq.com"})
    assert not get_notify_public(db)["has_smtp_password"]


def test_chat_request_uses_completion_limit():
    with patch("opportunity_radar.llm.httpx.Client") as mock:
        post=mock.return_value.__enter__.return_value.post
        post.return_value=httpx.Response(200,json={"choices":[{"message":{"content":"ok"}}]},
            request=httpx.Request("POST","https://example.org/v1/chat/completions"))
        client=LLMClient(base_url="https://example.org/v1",api_key="test",model="gpt-5.4-mini")
        client.chat([{"role":"user","content":"test"}],max_tokens=130)
        payload=post.call_args.kwargs["json"]
        assert payload["max_completion_tokens"]==130
        assert "temperature" not in payload


def test_deepseek_presets_retain_classic_and_latest_models():
    ds_models = LLM_PROVIDERS["deepseek"]["models"]
    assert "deepseek-flash" in ds_models
    assert "deepseek-v4-pro" in ds_models
    assert "deepseek-chat" in ds_models
    assert "deepseek-reasoner" in ds_models
