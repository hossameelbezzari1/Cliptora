# Dynamic Schema Engine

Node parameter UIs are generated from `parameters_schema`. A node can keep using
the compact legacy condition syntax, while new schemas can use nested paths and
logical or comparison operators.

## Conditional fields

```python
"temperature": {
    "type": "number",
    "visible_if": {
        "provider": {"$in": ["openai", "gemini"]},
        "advanced.enabled": True,
    },
}
```

Conditions support `$eq`, `$ne`, `$in`, `$nin`, `$exists`, `$truthy`,
`$contains`, `$gt`, `$gte`, `$lt`, and `$lte`. Groups use `all`, `any`, or
`not`. `disabled_if` accepts the same format. Set `clear_when_hidden` to `True`
when a hidden value must be removed from the node settings.

## Dynamic types and schemas

```python
"default": {
    "type": "string",
    "dynamic_schema": {
        "depends_on": "type",
        "cases": {
            "number": {"type": "number"},
            "checkbox": {"type": "boolean"},
            "textarea": {"type": "string", "widget": "textarea"},
        },
        "default": {"type": "string"},
    },
}
```

`dynamic_schema.rules` can additionally apply multiple schema patches. Each
rule contains `when` and `schema`. Existing values are coerced when the selected
schema changes.

## Derived values

Use `value_from` to keep a field synchronized with another value:

```python
"resolved_model": {
    "type": "string",
    "value_from": {
        "path": "provider",
        "cases": {
            "openai": "gpt-5",
            "gemini": "gemini-2.5-pro",
        },
        "fallback": "",
    },
}
```

A string `value_from`, such as `"advanced.model"`, is shorthand for a direct
path lookup.

## Widgets

Widgets are resolved through the shared registry. Supported canonical widgets
include `text`, `textarea`, `number`, `boolean`, `select`, `array`, `object`,
`json`, `upstream`, `messages`, `model`, `credential`, and the browser resource
widgets. Compatibility aliases such as `list`, `collection`, `dropdown`,
`switch`, and `multiline` resolve to the same shared components.
