"""r49 supersedes r48's temporary compact card with the exact Stage 2 form."""
from pathlib import Path
import ast

SOURCE = (Path(__file__).resolve().parents[1] / 'expert_stage_layout.py').read_text(encoding='utf-8')


def test_shared_stage_two_form_metrics():
    ast.parse(SOURCE)
    for token in ('context_form = QFormLayout(context_form_widget)',
                  'caption.setFixedWidth(240)', 'value.setFixedSize(520, 44)',
                  'context_form.setHorizontalSpacing(12)',
                  'context_form.setVerticalSpacing(12)',
                  'context_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)',
                  'context_form.setContentsMargins(0, 0, 0, 0)'):
        assert token in SOURCE
    assert 'expertStageContextCard' not in SOURCE


def test_primary_actions_follow_form_inside_scroll_like_stage_two():
    assert 'content.addWidget(primary_heading)' in SOURCE
    assert 'content.addWidget(primary_widget)' in SOURCE
    assert 'outer.addWidget(primary_widget)' not in SOURCE
    assert SOURCE.index('content.addWidget(primary_widget)') < SOURCE.index('scroll.setWidget(panel)')


def test_live_routing_and_existing_handlers_retained():
    for token in ('host._navigation_activate_route(r)', 'host._open_expert_overview()',
                  "3: ('build',)", "4: ('import-package',)", "5: ('sign',)",
                  'host.local_package_review', 'host.release_inspect_button'):
        assert token in SOURCE
