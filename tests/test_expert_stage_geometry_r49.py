"""Compare downstream stages directly to the accepted Stage 2 geometry."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_page_builders.py')
)
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text('utf-8')


def test_stage_two_reference_is_exact():
    assert 'group_layout.addWidget(caption)' in MAIN
    assert 'field.setFixedHeight(44)' in MAIN
    assert 'profile_form.setHorizontalSpacing(12)' in MAIN
    assert 'profile_form.setVerticalSpacing(9)' in MAIN
    assert 'profile_form.setColumnStretch(1, 1)' in MAIN


def test_downstream_form_uses_same_fixed_metrics():
    ast.parse(STAGES)
    assert 'QFormLayout(context_form_widget)' in STAGES
    assert 'caption.setFixedWidth(240)' in STAGES
    assert 'value.setFixedSize(520, 44)' in STAGES
    assert 'context_form.setHorizontalSpacing(12)' in STAGES
    assert 'context_form.setVerticalSpacing(12)' in STAGES
    assert 'context_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)' in STAGES
    assert 'context_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)' in STAGES
    assert 'context_form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)' in STAGES
    assert 'expertStageContextCard' not in STAGES


def test_all_stage_actions_share_same_scroll_flow_as_config():
    assert 'content.addWidget(primary_widget)' in STAGES
    # Primary actions remain fixed outside the long scrolling tool list.
    assert 'outer.addWidget(primary_widget)' in STAGES
    assert 'content.addWidget(context_form_widget, 0, Qt.AlignLeft)' in STAGES
