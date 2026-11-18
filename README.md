# Carry-On Stylist

![The local planner packs a blazer for dinner, then shorts for the coast, around the same blue Oxford shirt](docs/demo.gif)

Pack around one garment. Choose a trip and get a packing list from a 15-piece wardrobe, filtered by palette, weather, and dress code. The local demo uses a sample shirt with a fixed garment profile and runs without Azure credentials.

## Run locally

With Python 3.12 and [uv](https://docs.astral.sh/uv/) installed, run these commands from the repository root.

```sh
uv sync --locked
uv run flask --app stylist run --port 8000
```

Open **http://127.0.0.1:8000**, choose a trip, and select **Build my outfit**.

## Azure reference architecture

In Azure mode, the vision model identifies the garment, calls a Pandas wardrobe search, and uses the matches to suggest an outfit.

![Flask on AKS calls Azure OpenAI, filters a wardrobe with Pandas, and exports telemetry to Application Insights](docs/architecture.svg)

[Editable draw.io diagram](docs/architecture.drawio) · [AKS manifest](deploy/aks.yaml) · [Monitoring queries](deploy/monitoring.kql)
