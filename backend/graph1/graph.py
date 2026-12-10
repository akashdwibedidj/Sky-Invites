"""
graph1/graph.py
Assembles the Graph 1 LangGraph StateGraph (v2).

Flow:
  START
    → split_scenes
    → style_bible
    → [Send ×N] build_prompt_scene          (parallel prompts)
    → collect_prompts
    → story_mode ? generate_images_sequential
                 : [Send ×N] generate_image_scene   (parallel, each retried alone)
    → collect_images
    → layout_text                            (computed in code, no LLM)
    → END

Run with a concurrency cap and (optionally) a checkpointer for resume:
    graph = build_graph(checkpointer=checkpointer)      # e.g. PostgresSaver / MemorySaver
    graph.invoke(state, config={"max_concurrency": 4,
                                "configurable": {"thread_id": invitation_id}})
"""

import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send


# ── Graph state ───────────────────────────────────────────────────────────────

class Graph1State(TypedDict):
    invitation_id: str
    input: dict
    style_bible: dict | None
    scenes: list                                      # rewritten by split/collect/layout nodes
    _current_scene: dict | None                       # scratch field set per Send worker
    _prompt_results: Annotated[list, operator.add]    # from build_prompt_scene
    _image_results: Annotated[list, operator.add]     # from generate_image_scene(s)
    _scan_results: Annotated[list, operator.add]      # from scan_image_scene


# ── Fan-out routers ───────────────────────────────────────────────────────────

def _payload(state: Graph1State, scene: dict) -> dict:
    """Send workers only get what they need (not the growing result lists)."""
    return {
        "invitation_id": state["invitation_id"],
        "input": state["input"],
        "style_bible": state.get("style_bible"),
        "_current_scene": scene,
        "all_scenes": [
            {"scene_index": s.get("scene_index"), "visual_direction": s.get("visual_direction")}
            for s in (state.get("scenes") or [])
        ],
    }


def _route_build_prompts(state: Graph1State) -> list[Send]:
    return [Send("build_prompt_scene", _payload(state, sc)) for sc in state["scenes"]]


def _route_generate_images(state: Graph1State):
    if state["input"].get("story_mode"):
        return "generate_images_sequential"   # needs previous image → must be sequential
    return [Send("generate_image_scene", _payload(state, sc)) for sc in state["scenes"]]


def _route_scan_images(state: Graph1State) -> list[Send]:
    return [Send("scan_image_scene", _payload(state, sc)) for sc in state["scenes"]]


# ── Graph builder ─────────────────────────────────────────────────────────────

def build_graph(checkpointer=None):
    import config
    from graph1.nodes import (
        build_prompt_scene,
        collect_images,
        collect_prompts,
        generate_image_scene,
        generate_images_sequential,
        layout_text,
        scan_image_scene,
        split_scenes,
        style_bible,
    )

    b = StateGraph(Graph1State)

    b.add_node("split_scenes",                split_scenes)
    b.add_node("style_bible",                 style_bible)
    b.add_node("build_prompt_scene",          build_prompt_scene)
    b.add_node("collect_prompts",             collect_prompts)
    b.add_node("generate_image_scene",        generate_image_scene)
    b.add_node("generate_images_sequential",  generate_images_sequential)
    b.add_node("collect_images",              collect_images)
    b.add_node("layout_text",                 layout_text)

    b.add_edge(START, "split_scenes")
    b.add_edge("split_scenes", "style_bible")

    b.add_conditional_edges("style_bible", _route_build_prompts, ["build_prompt_scene"])
    b.add_edge("build_prompt_scene", "collect_prompts")

    b.add_conditional_edges(
        "collect_prompts",
        _route_generate_images,
        ["generate_image_scene", "generate_images_sequential"],
    )
    b.add_edge("generate_image_scene", "collect_images")
    b.add_edge("generate_images_sequential", "collect_images")

    if config.SCAN_LAYOUT_MODE == "ai":
        b.add_node("scan_image_scene", scan_image_scene)
        b.add_conditional_edges("collect_images", _route_scan_images, ["scan_image_scene"])
        b.add_edge("scan_image_scene", "layout_text")
    else:
        b.add_edge("collect_images", "layout_text")

    b.add_edge("layout_text", END)

    return b.compile(checkpointer=checkpointer)