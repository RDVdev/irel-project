"""JSON schema used to validate structured pedagogical flow outputs."""

DAG_OUTPUT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "video_id",
        "video_url",
        "languages",
        "concepts",
        "dependencies",
        "pedagogical_flow",
    ],
    "properties": {
        "video_id": {"type": "string", "minLength": 1},
        "video_url": {"type": "string", "minLength": 1},
        "languages": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "string", "minLength": 1},
        },
        "concepts": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "canonical_name", "aliases", "summary"],
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "canonical_name": {"type": "string", "minLength": 1},
                    "aliases": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                    },
                    "summary": {"type": "string", "minLength": 1},
                },
            },
        },
        "dependencies": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["source", "target", "relation", "confidence", "rationale"],
                "properties": {
                    "source": {"type": "string", "minLength": 1},
                    "target": {"type": "string", "minLength": 1},
                    "relation": {"type": "string", "enum": ["prerequisite"]},
                    "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                    "rationale": {"type": "string", "minLength": 1},
                },
            },
        },
        "pedagogical_flow": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "string", "minLength": 1},
        },
    },
}
