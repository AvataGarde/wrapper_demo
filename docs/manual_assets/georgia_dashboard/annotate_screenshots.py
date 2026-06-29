from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


BASE = Path(__file__).resolve().parent
OUT = BASE / "numbered"
OUT.mkdir(exist_ok=True)


def font(size: int, bold: bool = False):
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


FONT_TITLE = font(24, True)
FONT_BODY = font(18)
FONT_SMALL = font(15)
FONT_MARKER = font(18, True)

PANEL_W = 470
MARGIN = 18
BLUE = (30, 101, 185)
BLUE_DARK = (18, 74, 138)
ORANGE = (226, 117, 29)
PANEL_BG = (249, 250, 252)
TEXT = (31, 41, 55)
MUTED = (88, 101, 119)


def wrap(draw: ImageDraw.ImageDraw, text: str, max_width: int, fnt) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        trial = " ".join(current + [word])
        if draw.textbbox((0, 0), trial, font=fnt)[2] <= max_width:
            current.append(word)
        else:
            if current:
                lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    if not lines:
        return [""]
    return lines


def draw_round_rect(draw: ImageDraw.ImageDraw, box, fill, outline=None, width=1, radius=14):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def draw_number_marker(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, fill):
    draw.ellipse((x - 19, y - 19, x + 19, y + 19), fill="white", outline=(180, 190, 205), width=2)
    draw.ellipse((x - 15, y - 15, x + 15, y + 15), fill=fill, outline="white", width=2)
    bbox = draw.textbbox((0, 0), text, font=FONT_MARKER)
    draw.text(
        (x - (bbox[2] - bbox[0]) / 2, y - (bbox[3] - bbox[1]) / 2 - 1),
        text,
        font=FONT_MARKER,
        fill="white",
    )


def annotate(image_name: str, output_name: str, title: str, callouts: list[dict]):
    src = Image.open(BASE / image_name).convert("RGB")
    width, height = src.size
    canvas = Image.new("RGB", (width + PANEL_W, height), "white")
    canvas.paste(src, (0, 0))
    draw = ImageDraw.Draw(canvas)

    panel_x = width
    draw.rectangle((panel_x, 0, panel_x + PANEL_W, height), fill=PANEL_BG)
    draw.line((panel_x, 0, panel_x, height), fill=(220, 226, 235), width=2)
    draw.text((panel_x + MARGIN, MARGIN), title, font=FONT_TITLE, fill=TEXT)
    draw.text(
        (panel_x + MARGIN, MARGIN + 31),
        "Numbered markers on the screenshot match the cards below.",
        font=FONT_SMALL,
        fill=MUTED,
    )

    top = MARGIN + 62
    available_h = height - top - MARGIN
    card_h = max(88, min(128, available_h // max(1, len(callouts)) - 8))
    card_gap = 8

    for idx, item in enumerate(callouts, start=1):
        px, py = item["point"]
        cy = int(top + (idx - 1) * (card_h + card_gap) + card_h / 2)
        card_top = top + (idx - 1) * (card_h + card_gap)
        card_box = (panel_x + MARGIN, card_top, panel_x + PANEL_W - MARGIN, card_top + card_h)
        draw_round_rect(draw, card_box, fill=(255, 255, 255), outline=(221, 228, 238), width=1, radius=12)

        marker_fill = ORANGE if item.get("accent") else BLUE
        marker_text = str(idx)
        draw_number_marker(draw, px, py, marker_text, marker_fill)

        draw.ellipse((panel_x + MARGIN + 12, cy - 13, panel_x + MARGIN + 38, cy + 13), fill=marker_fill)
        bbox = draw.textbbox((0, 0), marker_text, font=FONT_SMALL)
        draw.text((panel_x + MARGIN + 25 - (bbox[2] - bbox[0]) / 2, cy - (bbox[3] - bbox[1]) / 2 - 1), marker_text, font=FONT_SMALL, fill="white")

        tx = panel_x + MARGIN + 50
        ty = card_top + 12
        draw.text((tx, ty), item["label"], font=FONT_SMALL, fill=BLUE_DARK)
        ty += 22
        for line in wrap(draw, item["text"], PANEL_W - MARGIN * 2 - 56, FONT_BODY):
            draw.text((tx, ty), line, font=FONT_BODY, fill=TEXT)
            ty += 21
            if ty > card_top + card_h - 19:
                break

    canvas.save(OUT / output_name, quality=92)


PAGES = [
    {
        "image": "home.png",
        "output": "home_numbered.png",
        "title": "Home Page",
        "callouts": [
            {"point": (145, 165), "label": "Page navigation", "text": "Use the desktop sidebar or the phone Pages row to move between dashboard pages."},
            {"point": (260, 438), "label": "Package selector", "text": "Choose the weekly package. Labels show the 7 day period and collection dates."},
            {"point": (1170, 160), "label": "Selected week", "text": "The banner identifies which week is being analyzed, not just the report file name."},
            {"point": (1175, 500), "label": "KPI summary", "text": "Cards summarize planned cells, statuses, unknown domains, and source counts."},
            {"point": (1175, 640), "label": "Artifacts", "text": "Report, chart, data, and review counts show what the package contains."},
        ],
    },
    {
        "image": "weekly_run_setup.png",
        "output": "weekly_run_setup_numbered.png",
        "title": "Weekly Run Setup",
        "callouts": [
            {"point": (145, 126), "label": "Current page", "text": "This page controls server-side weekly jobs and shows job feedback."},
            {"point": (390, 456), "label": "Run mode", "text": "Plan-only checks commands, report-only rebuilds artifacts, run-live collects provider responses."},
            {"point": (980, 456), "label": "Previous baseline", "text": "One earlier package used as the baseline for week-over-week package outputs."},
            {"point": (900, 690), "label": "Setup controls", "text": "The date, mode, baseline, API key, and start controls begin below the explanation."},
        ],
    },
    {
        "image": "weekly_run_setup_controls.png",
        "output": "weekly_run_setup_controls_numbered.png",
        "title": "Run Controls",
        "callouts": [
            {"point": (560, 72), "label": "Week date", "text": "Choose the week to build. The dashboard turns this into the pipeline command."},
            {"point": (765, 72), "label": "Run mode", "text": "Pick plan-only, report-only, or run-live. Live mode can spend provider credits."},
            {"point": (1160, 72), "label": "Baseline week", "text": "Select one previous baseline package, or choose none for a standalone package."},
            {"point": (1165, 260), "label": "API keys", "text": "Optional per-job keys. Blank fields inherit server defaults from the running environment."},
            {"point": (530, 356), "label": "Start job", "text": "Creates a background job record and streams progress/logs into the page."},
        ],
    },
    {
        "image": "batch_progress.png",
        "output": "batch_progress_numbered.png",
        "title": "Batch Progress",
        "callouts": [
            {"point": (470, 402), "label": "Batch manifests", "text": "Shows the physical batch files that make up the selected weekly package."},
            {"point": (830, 402), "label": "Status counts", "text": "Ok, partial, and failed columns describe collection completeness by batch."},
            {"point": (1080, 470), "label": "Field definitions", "text": "The rail explains each table column and how physical batches map to logical repeats."},
            {"point": (575, 348), "label": "Repeat coverage", "text": "Logical repeats show which repeated runs are represented by each batch."},
        ],
    },
    {
        "image": "source_category.png",
        "output": "source_category_numbered.png",
        "title": "Source Category",
        "callouts": [
            {"point": (520, 380), "label": "Caveat reminders", "text": "These chips keep interpretation limits visible before reading source metrics."},
            {"point": (560, 468), "label": "View tabs", "text": "Switch between the selected-week view, multi-week comparison, and generated artifacts."},
            {"point": (700, 600), "label": "Source-role filter", "text": "Use cited and searched roles to focus the source occurrence view."},
            {"point": (720, 690), "label": "Category chart", "text": "Charts count enriched source occurrences by category, domain, provider, and role."},
        ],
    },
    {
        "image": "enrichment_legal_signals.png",
        "output": "enrichment_legal_signals_numbered.png",
        "title": "Enrichment Signals",
        "callouts": [
            {"point": (520, 352), "label": "Caveat reminders", "text": "These chips state what the automated signals must not be interpreted as."},
            {"point": (790, 470), "label": "Attribute selector", "text": "Choose which machine-visible enrichment field to inspect."},
            {"point": (790, 552), "label": "Source-role selector", "text": "Choose whether to summarize cited sources, searched sources, or both."},
            {"point": (710, 620), "label": "Attribute chart", "text": "Bars show the distribution of the selected signal by provider or source role."},
        ],
    },
    {
        "image": "faithful_diversity.png",
        "output": "faithful_diversity_numbered.png",
        "title": "Faithful Diversity",
        "callouts": [
            {"point": (525, 365), "label": "Caveat reminders", "text": "These chips keep metric limitations visible before reading the charts."},
            {"point": (540, 468), "label": "Metric family tabs", "text": "Switch between relevance, diversity, coverage, claim support, and generated charts."},
            {"point": (790, 552), "label": "Metric selector", "text": "Choose the specific metric plotted in the visible chart."},
            {"point": (715, 585), "label": "Metric chart", "text": "The chart shows the selected Faithful/Diversity metric without recomputing the package."},
        ],
    },
    {
        "image": "weekly_comparison.png",
        "output": "weekly_comparison_numbered.png",
        "title": "Weekly Comparison",
        "callouts": [
            {"point": (146, 430), "label": "Selected package", "text": "The sidebar still controls the current package context."},
            {"point": (650, 505), "label": "Multi-week selector", "text": "Select two or more weekly packages to compare trends."},
            {"point": (530, 392), "label": "Caveat reminders", "text": "Chips keep the interpretation limits visible while comparing weeks."},
            {"point": (710, 626), "label": "Timeline metric", "text": "Choose the package-level metric plotted across the selected weeks."},
            {"point": (900, 690), "label": "Comparison outputs", "text": "Scroll down for domain churn, category shifts, and diversity trends."},
        ],
    },
    {
        "image": "manual_review.png",
        "output": "manual_review_numbered.png",
        "title": "Manual Review",
        "callouts": [
            {"point": (520, 356), "label": "Primary workflow note", "text": "The combined unknown-domain file is the main review workflow."},
            {"point": (520, 525), "label": "Combined review file", "text": "Download unknown_domains_for_review.csv as the primary review queue in editor mode."},
            {"point": (900, 356), "label": "Field definitions", "text": "The page explains required columns, action columns, and blank-cell behavior."},
            {"point": (710, 585), "label": "Review table", "text": "Rows list domains needing a human category or publisher correction."},
        ],
    },
    {
        "image": "manual_review_upload.png",
        "output": "manual_review_upload_numbered.png",
        "title": "Review Example CSV",
        "callouts": [
            {"point": (585, 455), "label": "Example table", "text": "Use this as the model for the completed annotation CSV."},
            {"point": (640, 356), "label": "Upload format", "text": "The text states the required domain column and allowed action columns."},
            {"point": (905, 390), "label": "Action columns", "text": "Fill suggested category, publisher, notes, or remove. Blank cells mean no change."},
            {"point": (510, 584), "label": "Example download", "text": "The example CSV can be downloaded and edited in Excel or a text editor."},
        ],
    },
    {
        "image": "manual_review_validate2.png",
        "output": "manual_review_validate_numbered.png",
        "title": "Validate Upload",
        "callouts": [
            {"point": (640, 390), "label": "Validator section", "text": "Upload a completed copy of the combined queue or a CSV matching the example."},
            {"point": (740, 505), "label": "Instructions", "text": "The page states the required domain column and allowed action columns."},
            {"point": (790, 592), "label": "Read-only gate", "text": "In viewer mode, upload is blocked until an admin unlocks editor mode."},
            {"point": (790, 670), "label": "No silent write", "text": "domains.yaml is updated only after explicit authorized apply and backup."},
        ],
    },
]


def main():
    for page in PAGES:
        annotate(page["image"], page["output"], page["title"], page["callouts"])
    print(f"Wrote {len(PAGES)} numbered screenshots to {OUT}")


if __name__ == "__main__":
    main()
