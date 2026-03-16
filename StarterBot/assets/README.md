# 🎨 Assets

This directory contains static assets used by the bot for image generation, user info cards, welcome banners, and other visual features.

---

## Contents

### Fonts

| File | Description |
|---|---|
| `font.ttf` | Primary font for text rendering |
| `font2.ttf` | Secondary/alternate font |
| `hiroko.ttf` | Decorative font for special text |

### Images

| File | Description |
|---|---|
| `bg2.jpg` | Background image for generated cards |
| `circle.png` | Circle mask/overlay for profile pictures |
| `upic.png` | Default user picture placeholder |
| `userinfo.png` | Template for user info cards |
| `wel2.png` | Template for welcome banners |

---

## Usage

Import the assets path in your plugin to use these files:

```python
import os

ASSETS_DIR = os.path.dirname(__file__)

# Load a font
font_path = os.path.join(ASSETS_DIR, "font.ttf")

# Load a background image
bg_path = os.path.join(ASSETS_DIR, "bg2.jpg")
```

### Example: Generating a Welcome Image with Pillow

```python
from PIL import Image, ImageDraw, ImageFont
import os

ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")


def create_welcome_image(username: str, output_path: str):
    """Generate a welcome banner for a new member."""
    # Load template and font
    template = Image.open(os.path.join(ASSETS_DIR, "wel2.png"))
    font = ImageFont.truetype(os.path.join(ASSETS_DIR, "font.ttf"), size=32)

    # Draw username on the template
    draw = ImageDraw.Draw(template)
    draw.text((100, 200), f"Welcome, {username}!", font=font, fill="white")

    template.save(output_path)
    return output_path
```

---

## Adding New Assets

1. Place the file in this directory (`StarterBot/assets/`)
2. Use descriptive filenames (e.g., `goodbye_banner.png`, `bold_font.ttf`)
3. Keep file sizes reasonable — large assets increase container image size
4. Prefer PNG for images with transparency, JPEG for photos/backgrounds
