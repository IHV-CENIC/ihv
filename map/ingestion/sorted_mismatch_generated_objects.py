"""Record collision-safe generated text objects for sorted-media corrections."""

from __future__ import annotations


def record_generated_text_object(
    generated_objects: list[dict[str, str]],
    *,
    destination_key: str,
    content: str,
    relation_type: str,
) -> None:
    """Add one generated text object unless an identical destination is already planned.

    Args:
        generated_objects: Mutable generated-object collection for the current correction plan.
        destination_key: Full destination object key.
        content: UTF-8 text payload to write.
        relation_type: Durable relationship represented by the generated object.

    Raises:
        RuntimeError: If another payload already targets the destination key.
    """

    existing = next(
        (item for item in generated_objects if item["destination_key"] == destination_key),
        None,
    )
    if existing and existing["content"] != content:
        raise RuntimeError(f"planned generated-object collision: {destination_key}")
    if existing:
        return
    generated_objects.append(
        {
            "content": content,
            "content_type": "text/plain; charset=utf-8",
            "destination_key": destination_key,
            "relation_type": relation_type,
        }
    )


__all__ = ["record_generated_text_object"]
