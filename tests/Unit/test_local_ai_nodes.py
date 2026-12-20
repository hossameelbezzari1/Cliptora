from pathlib import Path

from app.http.Routes import router
from app.services import GeneralAIModels
from app.workflows.engine.Registry import node_metadata


LOCAL_AI_NODES = {
    "ai.qwen_local": ("qwen", "brand:qwen"),
    "ai.jais_local": ("jais", "brand:jais"),
    "ai.translategemma_local": (
        "translategemma",
        "brand:translategemma",
    ),
}


def test_local_ai_nodes_have_metadata_and_brand_icons():
    metadata = node_metadata()

    for node_type, (family, icon) in LOCAL_AI_NODES.items():
        node = metadata[node_type]
        properties = node["parameters_schema"]["properties"]

        assert node["family"] == family
        assert node["icon"] == icon
        assert node["family_icon"] == icon
        assert node["input_types"] == ["text", "json"]
        assert node["output_types"] == ["json"]
        assert {"model_source", "model", "prompt", "input_path"} <= set(
            properties
        )


def test_local_model_discovery_is_provider_scoped(tmp_path, monkeypatch):
    qwen = tmp_path / "qwen"
    nested = qwen / "nested"
    nested.mkdir(parents=True)
    (qwen / "first.gguf").write_bytes(b"one")
    (nested / "second.GGUF").write_bytes(b"two")
    (tmp_path / "outside.gguf").write_bytes(b"outside")
    monkeypatch.setattr(GeneralAIModels, "MODELS_ROOT", tmp_path)

    models = GeneralAIModels.local_models("qwen")

    assert [item["id"] for item in models] == [
        "first.gguf",
        "nested/second.GGUF",
    ]
    assert all(Path(item["path"]).is_relative_to(qwen) for item in models)


def test_ai_model_route_keeps_existing_workflow_routes():
    paths = {getattr(route, "path", "") for route in router.routes}

    assert "/api/v1/ai-models" in paths
    assert "/api/v1/workflow-type-catalog" in paths
    assert "/api/v1/workflow-type-compatibility" in paths
