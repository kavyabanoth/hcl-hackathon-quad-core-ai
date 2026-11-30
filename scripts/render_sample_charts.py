"""Render the sample-data charts to PNG without Streamlit (visual check)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frontend.charts import build_figure
from frontend.comparison import validate_comparison
from sample_data.mock_backends import SCENARIOS, DemoBackends, demo_workspace

out = Path(sys.argv[1] if len(sys.argv) > 1 else "chart_previews")
out.mkdir(parents=True, exist_ok=True)
workspace, backends = demo_workspace(), DemoBackends()
for metric, scenario in [("revenue", s) for s in SCENARIOS] + [("attrition", "complete")]:
    raw = backends.compare(metric, [], scenario).data
    figure = build_figure(validate_comparison(raw, metric, workspace.catalog()), sample=True)
    if figure is not None:
        figure.savefig(out / f"{metric}_{scenario}.png", dpi=110)
        print(out / f"{metric}_{scenario}.png")
