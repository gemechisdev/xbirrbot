# 📂 strings/

## Purpose

Multi-language localization system for StarterBot. All user-facing text is stored in YAML files and loaded at startup.

## Structure

```
strings/
├── __init__.py        # YAML loader + get_string() function
├── helpers.py         # Static help text constants (HELP_1, HELP_2, ...)
├── instruction.py     # Bot personality/system prompt definitions
└── langs/
    └── en.yml         # English language strings
```

## How It Works

### Loading

`__init__.py` scans `strings/langs/` for `.yml` files at import time:

1. English (`en.yml`) is loaded first as the base language.
2. Other language files are loaded and any missing keys fall back to English.
3. A `languages` dict maps language codes to their string dicts.

### Accessing Strings

```python
from strings import get_string

# Get all strings for a language
_ = get_string("en")

# Use a specific string with format placeholders
welcome = _["start_1"].format(user_name, bot_name)
```

### In Handlers (via @language decorator)

```python
from StarterBot.utils.decorators.language import language

@app.on_message(filters.command("hello"))
@language
async def hello(client, message, _):
    await message.reply(_["start_1"].format(
        message.from_user.first_name,
        "StarterBot"
    ))
```

## String Key Convention

Keys follow the format `category_N`:

| Prefix | Usage |
|--------|-------|
| `start_` | Welcome/start messages |
| `help_` | Help text |
| `ping_` | Ping response |
| `settings_` | Settings panel |
| `admin_` | Admin action messages |
| `general_` | General messages (used by decorators) |
| `error_` | Error messages |
| `maintenance_` | Maintenance mode |
| `sudo_` | Sudo user messages |

Placeholders use `{0}`, `{1}`, etc.

## Adding a New Language

1. Copy `en.yml` to a new file (e.g., `es.yml`).
2. Translate all values (keep the keys the same).
3. Set the `name` field (e.g., `name: 🇪🇸 Español`).
4. Missing keys automatically fall back to English.

## Adding New Strings

1. Add the key-value pair to `en.yml`.
2. Add translations to other language files (optional — falls back to English).
3. Use `_["my_key"]` in your handler.

```yaml
# In en.yml
my_feature_1: "✨ This is my new feature for {0}!"
```

```python
# In your handler
await message.reply(_["my_feature_1"].format(message.from_user.first_name))
```
